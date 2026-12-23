/* Plays saved MPEG-TS files with libVLC and hands decoded frames to the app.
 *
 * One player reads one unbroken run of files, <dir>/<id>.ts. It may only read ids below `until`,
 * which the app raises as downloads finish. While it waits for more it feeds VLC empty packets
 * instead of blocking, because VLC ignores pause while a read is blocked.
 *
 * libVLC is loaded at run time, so building needs no VLC headers. */
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>

typedef struct libvlc_instance_t libvlc_instance_t;
typedef struct libvlc_media_t libvlc_media_t;
typedef struct libvlc_media_player_t libvlc_media_player_t;
typedef ssize_t (*read_fn)(void *, unsigned char *, size_t);
typedef int (*seek_fn)(void *, uint64_t);
typedef unsigned (*format_fn)(void **, char *, unsigned *, unsigned *, unsigned *, unsigned *);

#define VLC_CALLS(X) \
    X(libvlc_instance_t *, libvlc_new, (int, const char *const *)) \
    X(libvlc_media_t *, libvlc_media_new_callbacks, (libvlc_instance_t *, void *, read_fn, seek_fn, void *, void *)) \
    X(void, libvlc_media_release, (libvlc_media_t *)) \
    X(libvlc_media_player_t *, libvlc_media_player_new_from_media, (libvlc_media_t *)) \
    X(void, libvlc_media_player_release, (libvlc_media_player_t *)) \
    X(int, libvlc_media_player_play, (libvlc_media_player_t *)) \
    X(void, libvlc_media_player_set_pause, (libvlc_media_player_t *, int)) \
    X(void, libvlc_media_player_stop, (libvlc_media_player_t *)) \
    X(int64_t, libvlc_media_player_get_time, (libvlc_media_player_t *)) \
    X(int, libvlc_media_player_get_state, (libvlc_media_player_t *)) \
    X(int, libvlc_media_player_set_rate, (libvlc_media_player_t *, float)) \
    X(int, libvlc_video_get_track_count, (libvlc_media_player_t *)) \
    X(int, libvlc_audio_get_track_count, (libvlc_media_player_t *)) \
    X(int, libvlc_audio_get_volume, (libvlc_media_player_t *)) \
    X(int, libvlc_audio_set_volume, (libvlc_media_player_t *, int)) \
    X(void, libvlc_video_set_format_callbacks, (libvlc_media_player_t *, format_fn, void (*)(void *))) \
    X(void, libvlc_video_set_callbacks, (libvlc_media_player_t *, void *(*)(void *, void **), \
        void (*)(void *, void *, void *const *), void (*)(void *, void *), void *))
#define DECLARE(ret, name, args) static ret (*name) args;
VLC_CALLS(DECLARE)

enum { VLC_PLAYING = 3, VLC_PAUSED = 4, VLC_STOPPED = 5, VLC_ENDED = 6, VLC_ERROR = 7 };
enum { NONE, OPENING, PLAYING, PAUSED, ENDED, FAILED };
#define HURRY_RATE 1.1f
enum { MAX_W = 1920, MAX_H = 1080, PACKET = 188 };

typedef struct {
    libvlc_media_player_t *player;
    char dir[1024];
    uint64_t id;
    FILE *file;
    atomic_uint_fast64_t until;
    atomic_bool closed, quit;
    bool pause, hurry, hurrying;
    int volume;
    pthread_mutex_t lock;
    uint8_t *front, *back;
    unsigned w, h;
    uint64_t shown, taken;
} Session;

static libvlc_instance_t *vlc;
static Session *now;

static bool load_from(const char *core, const char *lib) {
    if (core && !dlopen(core, RTLD_NOW | RTLD_GLOBAL)) return false;
    void *handle = dlopen(lib, RTLD_NOW);
    if (!handle) return false;
#define LOOK_UP(ret, name, args) if (!(name = (ret (*) args)dlsym(handle, #name))) return false;
    VLC_CALLS(LOOK_UP)
    return true;
}

/* 1 when VLC was found and started. */
uint32_t sbe_vlc_load(void) {
    if (vlc) return 1;
#ifdef __APPLE__
#define VLC_DIR "/Applications/VLC.app/Contents/MacOS"
    setenv("VLC_PLUGIN_PATH", VLC_DIR "/plugins", 1);
    if (!load_from(VLC_DIR "/lib/libvlccore.dylib", VLC_DIR "/lib/libvlc.dylib")) return 0;
#else
    if (!load_from(NULL, "libvlc.so.5")) return 0;
#endif
    const char *args[] = { "--quiet", "--no-video-title-show", "--no-osd", "--no-spu" };
    vlc = libvlc_new(4, args);
    return vlc != NULL;
}

static ssize_t on_read(void *opaque, unsigned char *out, size_t size) {
    Session *s = opaque;
    for (;;) {
        if (atomic_load(&s->quit)) return -1;
        if (!s->file) {
            /* `closed` is read first: the app sets `until` before it, so a closed run is complete. */
            bool closed = atomic_load(&s->closed);
            if (s->id >= atomic_load(&s->until)) {
                if (closed) return 0;
                usleep(10000);
                size_t n = size / PACKET;
                if (n > 5) n = 5;
                if (n == 0) { out[0] = 0xff; return 1; }
                memset(out, 0xff, n * PACKET);
                for (size_t i = 0; i < n; i++) {
                    unsigned char *p = out + i * PACKET;
                    p[0] = 0x47; p[1] = 0x1f; p[3] = 0x10;
                }
                return (ssize_t)(n * PACKET);
            }
            char path[1100];
            snprintf(path, sizeof path, "%s/%llu.ts", s->dir, (unsigned long long)s->id);
            s->file = fopen(path, "rb");
            if (!s->file) { s->id++; continue; }
        }
        size_t got = fread(out, 1, size, s->file);
        if (got) return (ssize_t)got;
        fclose(s->file);
        s->file = NULL;
        s->id++;
    }
}

/* Never used, but VLC only honours pause for inputs that claim they can seek. */
static int on_seek(void *opaque, uint64_t offset) { (void)opaque; (void)offset; return -1; }

static unsigned on_format(void **opaque, char *chroma, unsigned *w, unsigned *h, unsigned *pitch, unsigned *lines) {
    Session *s = *opaque;
    unsigned fw = *w, fh = *h;
    /* H.264 pads heights to a multiple of 16, and VLC reports the padded size. */
    if (fh == 1088) fh = 1080;
    if (fw > MAX_W) { fh = (unsigned)((uint64_t)fh * MAX_W / fw); fw = MAX_W; }
    if (fh > MAX_H) { fw = (unsigned)((uint64_t)fw * MAX_H / fh); fh = MAX_H; }
    fw &= ~7u; fh &= ~1u;
    if (fw == 0 || fh == 0) return 0;
    uint8_t *a = calloc(4, (size_t)fw * fh), *b = calloc(4, (size_t)fw * fh);
    if (!a || !b) { free(a); free(b); return 0; }
    pthread_mutex_lock(&s->lock);
    free(s->front); free(s->back);
    s->front = a; s->back = b; s->w = fw; s->h = fh; s->taken = s->shown;
    pthread_mutex_unlock(&s->lock);
    memcpy(chroma, "BGRA", 4);
    *w = fw; *h = fh; *pitch = fw * 4; *lines = fh;
    return 1;
}
static void *on_lock(void *opaque, void **planes) { planes[0] = ((Session *)opaque)->back; return NULL; }
static void on_display(void *opaque, void *picture) {
    (void)picture;
    Session *s = opaque;
    pthread_mutex_lock(&s->lock);
    uint8_t *t = s->front; s->front = s->back; s->back = t;
    s->shown++;
    pthread_mutex_unlock(&s->lock);
}

static void *dispose(void *opaque) {
    Session *s = opaque;
    libvlc_media_player_stop(s->player);
    libvlc_media_player_release(s->player);
    if (s->file) fclose(s->file);
    free(s->front); free(s->back);
    pthread_mutex_destroy(&s->lock);
    free(s);
    return NULL;
}

/* Stopping can wait on VLC's threads, so it never happens on the window's thread. */
void sbe_vlc_close(void) {
    Session *s = now;
    now = NULL;
    if (!s) return;
    atomic_store(&s->quit, true);
    pthread_t t;
    if (pthread_create(&t, NULL, dispose, s) == 0) pthread_detach(t); else dispose(s);
}

void sbe_vlc_feed(uint64_t until, uint32_t closed) {
    if (!now) return;
    atomic_store(&now->until, until);
    if (closed) atomic_store(&now->closed, true);
}

/* 1 when playback of <dir>/<id>.ts began. Replaces whatever was playing. */
uint32_t sbe_vlc_open(const char *dir, uint64_t id, uint64_t until, uint32_t closed, uint32_t pause, int32_t volume) {
    sbe_vlc_close();
    if (!sbe_vlc_load()) return 0;
    Session *s = calloc(1, sizeof *s);
    if (!s) return 0;
    pthread_mutex_init(&s->lock, NULL);
    snprintf(s->dir, sizeof s->dir, "%s", dir);
    s->id = id; s->pause = pause; s->volume = volume;
    atomic_store(&s->until, until);
    atomic_store(&s->closed, closed != 0);
    libvlc_media_t *media = libvlc_media_new_callbacks(vlc, NULL, on_read, on_seek, NULL, s);
    if (media) { s->player = libvlc_media_player_new_from_media(media); libvlc_media_release(media); }
    if (!s->player) { pthread_mutex_destroy(&s->lock); free(s); return 0; }
    libvlc_video_set_callbacks(s->player, on_lock, NULL, on_display, s);
    libvlc_video_set_format_callbacks(s->player, on_format, NULL);
    now = s;
    return libvlc_media_player_play(s->player) == 0;
}

void sbe_vlc_pause(uint32_t on) { if (now) now->pause = on; }
void sbe_vlc_hurry(uint32_t on) { if (now) now->hurry = on; }
void sbe_vlc_volume(int32_t percent) { if (now) now->volume = percent; }

/* Applies the wanted pause and volume, which VLC drops when asked too early, and returns the state.
 * A player opened paused still shows its first frame, silently. Sound alone has no frame to wait for. */
uint32_t sbe_vlc_tick(void) {
    Session *s = now;
    if (!s) return NONE;
    int state = libvlc_media_player_get_state(s->player);
    pthread_mutex_lock(&s->lock);
    bool visible = s->shown > 0;
    pthread_mutex_unlock(&s->lock);
    bool only_sound = !visible && s->pause && libvlc_media_player_get_time(s->player) > 300
        && libvlc_audio_get_track_count(s->player) > 0 && libvlc_video_get_track_count(s->player) <= 0;
    if (s->hurry != s->hurrying && state == VLC_PLAYING) {
        s->hurrying = s->hurry;
        libvlc_media_player_set_rate(s->player, s->hurry ? HURRY_RATE : 1.0f);
    }
    if (s->pause && state == VLC_PLAYING && (visible || only_sound)) libvlc_media_player_set_pause(s->player, 1);
    if (!s->pause && state == VLC_PAUSED) libvlc_media_player_set_pause(s->player, 0);
    int volume = s->pause ? 0 : s->volume;
    if (libvlc_audio_get_volume(s->player) != volume) libvlc_audio_set_volume(s->player, volume);
    switch (state) {
        case VLC_PLAYING: return PLAYING;
        case VLC_PAUSED: return PAUSED;
        case VLC_STOPPED: case VLC_ENDED: return ENDED;
        case VLC_ERROR: return FAILED;
        default: return OPENING;
    }
}

int64_t sbe_vlc_time(void) { return now ? libvlc_media_player_get_time(now->player) : -1; }

uint64_t sbe_vlc_frames(void) {
    if (!now) return 0;
    pthread_mutex_lock(&now->lock);
    uint64_t n = now->shown;
    pthread_mutex_unlock(&now->lock);
    return n;
}

/* Copies out the newest frame and returns width << 32 | height, or 0 when there is no new one. */
uint64_t sbe_vlc_take(uint8_t *out, size_t size) {
    Session *s = now;
    if (!s) return 0;
    uint64_t got = 0;
    pthread_mutex_lock(&s->lock);
    size_t bytes = (size_t)s->w * s->h * 4;
    if (s->front && s->shown != s->taken && bytes <= size) {
        memcpy(out, s->front, bytes);
        s->taken = s->shown;
        got = (uint64_t)s->w << 32 | s->h;
    }
    pthread_mutex_unlock(&s->lock);
    return got;
}
