"""Runs the built app against streams and servers that misbehave, all scenarios at once.

    python3 tests/trouble.py [scenario ...]

Like e2e.py, this uses the real program without a window or sound. Takes about a minute.
Set APP to test another build.
"""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_server
from e2e import APP, BAR, OPEN, files, near, parse, silent_home

APP = os.environ.get("APP", APP)
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
MEDIA = os.path.join(tempfile.gettempdir(), "stream-buffer-test-media")
MASTER = ("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=640x360\nlow.m3u8\n"
          "#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720\nhigh.m3u8\n")


def playlist(first, names, target=2, tags={}, ended=False):
    out = ["#EXTM3U", f"#EXT-X-TARGETDURATION:{target}", f"#EXT-X-MEDIA-SEQUENCE:{first}"]
    for i, name in enumerate(names, first): out += [*tags.get(i, []), "#EXTINF:2.000,", name]
    return "\n".join(out + ["#EXT-X-ENDLIST"] * ended) + "\n"


def live(age, tag="hi", size=6, start=6, offset=0, **more):
    """A live playlist: `start` segments at first, one more every two seconds, the last `size` listed."""
    newest = min(int(age // 2) + start, 60)
    first = max(newest - size, 0)
    return playlist(first + offset, [f"{tag}{i}.ts" for i in range(first, newest)], **more)


def media(path):
    with open(f"{MEDIA}/{path}", "rb") as f: return f.read()


def make():
    """Adds to the usual test video: a clock that jumps ahead a minute at segment 10, and sound alone."""
    if not os.path.exists(f"{MEDIA}/lo59.ts"): os.makedirs(MEDIA, exist_ok=True); live_server.make(MEDIA)
    if os.path.exists(f"{MEDIA}/sound59.ts"): return
    def cut(*args): subprocess.run([FFMPEG, "-loglevel", "error", "-y", *args], check=True)
    for i in range(10, 40):
        cut("-copyts", "-i", f"{MEDIA}/hi{i}.ts", "-c", "copy", "-muxdelay", "0", "-muxpreload", "0", "-output_ts_offset", "60", "-f", "mpegts", f"{MEDIA}/leap{i}.ts")
    for i in range(10): shutil.copy(f"{MEDIA}/hi{i}.ts", f"{MEDIA}/leap{i}.ts")
    cut("-f", "lavfi", "-i", "sine=frequency=300:duration=120", "-c:a", "aac", "-f", "segment", "-segment_time", "2", "-segment_format", "mpegts", f"{MEDIA}/sound%d.ts")


class Server:
    """Answers with `route(path, age)`: text or bytes, an error number, or None to hang up."""
    def __init__(self, route):
        self.began, self.sent = None, []
        outer = self
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def do_GET(self):
                outer.began = outer.began or time.time()
                path = self.path.strip("/")
                body = route(path, time.time() - outer.began)
                if body is None: self.close_connection = True; return
                code, body = (body, b"no") if isinstance(body, int) else (200, body.encode() if isinstance(body, str) else body)
                if code == 200: outer.sent.append(path)
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.handle_error = lambda *_: None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{server.server_address[1]}/x.m3u8"


def play(route, script, settings={}, env={}, link=None, watch=None):
    """Runs one script. Returns what the app said at each `say`, the server, and the settings it saved."""
    server = Server(route)
    with silent_home(settings) as home:
        script = (OPEN.replace("{url}", link or server.url) + script).replace("{url}", server.url).replace("BAR", BAR)
        with open(f"{home}/script", "w") as f: f.write(script)
        app = subprocess.Popen([APP, "--script", f"{home}/script"], env={**os.environ, "STREAM_BUFFER_HOME": home, **env}, stderr=subprocess.PIPE, text=True)
        if watch: threading.Thread(target=watch, args=(home, app), daemon=True).start()
        try: _, err = app.communicate(timeout=100)
        except subprocess.TimeoutExpired: app.kill(); raise
        assert app.returncode == 0, err[-600:]
        with open(f"{home}/settings.json") as f: return parse(err), server, json.load(f)


def lag(s, t): return t - s[t]["pos"]


def outage():
    """The video files fail for eight seconds while the playlist goes on listing them."""
    s, server, _ = play(lambda p, age: (503 if 6 < age < 14 else media(p)) if p.endswith(".ts") else live(age, size=10, start=10),
        "4 say\n4.1 key space\n14 say\n18 say\n18.1 key space\n19 say\n35 say\n35.1 quit")
    missing = [i for i in range(24) if f"hi{i}.ts" not in server.sent]
    assert not missing, f"never saved: {missing}"
    assert near(s[35]["pos"] - s[19]["pos"], 16), "video was skipped"
    assert s[14]["trouble"] and not s[18]["trouble"], "the viewer wasn't told, or was told for too long"


def refused():
    """The playlist works, but the video files are a web page."""
    s, _, _ = play(lambda p, age: "<html>log in</html>" if p.endswith(".ts") else live(age), "8 say\n20 say\n20.1 quit")
    assert s[20]["stage"].startswith("failed") and s[8]["trouble"], "nobody was told"


def recording():
    """A long recording with a limit of one minute, watched here and there."""
    most = [0]
    def watch(home, app):
        while app.poll() is None: most[0] = max(most[0], 2 * sum(f.endswith(".ts") for f in files(home))); time.sleep(0.2)
    script = "".join(f"{3 + 3 * i} wake\n{3.1 + 3 * i:.1f} at {x} BAR/seek\n{5.5 + 3 * i} say\n" for i, x in enumerate((0.2, 0.5, 0.8, 0.4, 0.1)))
    s, _, _ = play(lambda p, age: media(f"hi{int(p[1:-3]) % 60}.ts") if p.endswith(".ts") else playlist(0, [f"s{i}.ts" for i in range(300)], ended=True),
        script + "18 quit", {"keep_minutes": 1}, watch=watch)
    assert most[0] <= 76, f"{most[0]} s on disk with a limit of 60 s"
    assert all(x["play"] == "running" for x in s.values()), "seeking stopped working"


def cuts():
    """An ad break or a restarted encoder every ten seconds must not add up to a longer delay."""
    tags = {i: ["#EXT-X-DISCONTINUITY"] for i in range(0, 60, 5)}
    s, _, _ = play(lambda p, age: media(p) if p.endswith(".ts") else live(age, tags=tags), "5 key space\n12 key space\n14 say\n49 say\n49.1 quit")
    assert near(lag(s, 49), lag(s, 14)), f"the delay grew by {lag(s, 49) - lag(s, 14):.1f} s"


def renumbered():
    """Every quality has its own segment numbers, and later the stream restarts from 0."""
    def route(p, age):
        if p.endswith(".ts"): return media(p)
        if p == "x.m3u8": return MASTER
        return live(age, "lo", offset=5000) if p == "low.m3u8" else live(age, offset=100)
    s, _, _ = play(route, "5 say\n5.1 key space\n6 say\n6.1 wake\n6.2 click BAR/buttons/quality\n6.4 click root/below/quality_row/menu/q360\n12 say\n12.1 key space\n30 say\n30.1 quit")
    assert near(s[12]["pos"], s[6]["pos"], 0.1), "changing the quality lost the place"
    assert near(s[30]["pos"] - s[12]["pos"], 17.9, 1.2) and near(s[30]["end"] - s[6]["end"], 24, 3), "video was skipped or repeated"

    def restart(p, age):
        if p.endswith(".ts"): return media(p)
        return live(age) if age < 10 else live(age - 10, "lo", start=1)
    s, _, _ = play(restart, "20 say\n30 say\n30.1 quit")
    assert near(s[30]["pos"] - s[20]["pos"], 10, 1.2), "the restarted stream wasn't followed"


def leap():
    """The encoder's clock jumps ahead a minute, and nothing in the playlist says so."""
    s, _, _ = play(lambda p, age: media(p) if p.endswith(".ts") else live(age, "leap"), "9 say\n33 say\n33.1 quit")
    assert near(s[33]["pos"] - s[9]["pos"], 24, 2.5) and not s[33]["holding"], "playback didn't get past the jump"


def sound():
    """A stream without a picture has to pause too."""
    s, _, _ = play(lambda p, age: media(p) if p.endswith(".ts") else live(age, "sound"), "4 key space\n6 say\n14 say\n14.1 key space\n18 say\n18.1 quit")
    assert near(s[14]["pos"], s[6]["pos"], 0.05) and s[18]["pos"] > s[14]["pos"] + 2, "it didn't pause, or didn't go on"


def lookups():
    """Two links whose lookup hangs must not hold up a third."""
    with tempfile.TemporaryDirectory() as tools:
        with open(f"{tools}/yt-dlp", "w") as f: f.write("#!/bin/sh\nexec sleep 40\n")
        os.chmod(f"{tools}/yt-dlp", 0o755)
        def other(link, t): return f"{t} click root/top/back\n{t + .1:.1f} click root/home/card/entry/link\n{t + .2:.1f} clear\n{t + .3:.1f} type {link}\n{t + .4:.1f} key enter\n"
        s, _, _ = play(lambda p, age: media(p) if p.endswith(".ts") else live(age), other("kick.com/b", 2) + other("{url}", 4) + "8 say\n8.1 quit",
            env={"PATH": f"{tools}:{os.environ['PATH']}"}, link="kick.com/a")
    assert s[8]["play"] == "running", "still waiting for the links before it"


def hands():
    """Double clicks, the volume bar at its silent end, and capitals."""
    route = lambda p, age: media(p) if p.endswith(".ts") else live(age, size=20, start=20)
    s, _, _ = play(route, """
        4 say\n4.1 at 0.5 root/video\n4.2 at 0.5 root/video\n6 say\n7 wake\n7.1 at 0 BAR/buttons/volume\n8 say\n8.05 key left\n9 say
        9.1 key K\n10 say\n10.1 key k\n11 key l\n12 say\n12.1 key l\n13 say\n14 quit""")
    assert not s[6]["paused"] and near(lag(s, 6), lag(s, 4), 0.7), "a double click paused the stream"
    assert s[9]["pos"] < s[8]["pos"] - 6, "Left didn't skip back after using the volume bar"
    assert s[10]["paused"], "Caps Lock turned the keys off"
    assert s[13]["pos"] > s[12]["pos"], "asking for live twice went back"


SCENARIOS = {f.__name__: f for f in (outage, refused, recording, cuts, renumbered, leap, sound, lookups, hands)}

if __name__ == "__main__":
    make()
    results = {}
    def one(name):
        try: SCENARIOS[name](); results[name] = "ok"
        except Exception as e: results[name] = f"FAILED {e!r}"
    jobs = [threading.Thread(target=one, args=(name,)) for name in sys.argv[1:] or SCENARIOS]
    [j.start() for j in jobs]
    [j.join() for j in jobs]
    for name, r in results.items(): print(f"{name}: {r}")
    sys.exit(any(r != "ok" for r in results.values()))
