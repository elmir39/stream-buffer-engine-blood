"""A pretend live stream on 127.0.0.1, for tests.

Each second of video shows its own number, so a screenshot proves which moment is on screen.
  /live.m3u8      live, two-second segments, the last 6 listed
  /master.m3u8    the same stream in two qualities
  /long.m3u8      live, with 54 seconds already listed
  /ends.m3u8      stops being live after 16 seconds
  /video.m3u8     a finished recording
  /flaky.m3u8     live, but the network is down from second 8 to second 20
"""
import http.server, os, shutil, subprocess, sys, threading, time

SECONDS, SEG, WINDOW = 120, 2, 6


def make(folder):
    def one(name, size):
        subprocess.run([shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc=size={size}:rate=30:duration={SECONDS}",
            "-f", "lavfi", "-i", f"sine=frequency=300:duration={SECONDS}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "60", "-keyint_min", "60",
            "-sc_threshold", "0", "-c:a", "aac", "-f", "segment", "-segment_time", str(SEG),
            "-segment_format", "mpegts", f"{folder}/{name}%d.ts"], check=True)
    jobs = [threading.Thread(target=one, args=a) for a in (("hi", "1280x720"), ("lo", "640x360"))]
    [j.start() for j in jobs]
    [j.join() for j in jobs]


def serve(folder, port=0):
    # The clock starts with the first request, so a slow app start doesn't matter.
    began = None

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a): pass

        def reply(self, code, body, kind="text/plain"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            nonlocal began
            began = began or time.time()
            path = self.path.split("?")[0].strip("/")
            age = time.time() - began
            down = 8 < age < 20 and (path.startswith("flaky") or "flaky" in self.path)
            if down: return self.reply(503, b"down")
            if path.endswith(".ts"):
                file = os.path.join(folder, os.path.basename(path))
                if not os.path.exists(file): return self.reply(404, b"gone")
                return self.reply(200, open(file, "rb").read(), "video/mp2t")
            if path == "master.m3u8":
                return self.reply(200, b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=640x360\nlow.m3u8\n"
                                       b"#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720\nlive.m3u8\n")
            name = path.removesuffix(".m3u8")
            if name not in ("live", "low", "ends", "video", "flaky", "long"): return self.reply(404, b"no")
            total = SECONDS // SEG
            newest = min(int(age // SEG) + WINDOW, total)
            first, done = max(newest - WINDOW, 0), newest == total
            if name == "long": newest = min(newest + 21, total); first, done = max(newest - 27, 0), newest == total
            if name == "ends" and age > 16: newest, first, done = 8 + WINDOW, 8, True
            if name == "video": newest, first, done = 20, 0, True
            out = ["#EXTM3U", "#EXT-X-TARGETDURATION:2", f"#EXT-X-MEDIA-SEQUENCE:{first}"]
            tag, extra = ("lo" if name == "low" else "hi"), ("?flaky" if name == "flaky" else "")
            for i in range(first, newest): out += ["#EXTINF:2.000,live", f"{tag}{i}.ts{extra}"]
            if done: out.append("#EXT-X-ENDLIST")
            self.reply(200, "\n".join(out).encode())

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    # The app hangs up mid-download when it quits, which is not an error here.
    server.handle_error = lambda *_: None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    folder = sys.argv[1]
    if not os.path.exists(f"{folder}/hi0.ts"): os.makedirs(folder, exist_ok=True); make(folder)
    print(serve(folder, int(sys.argv[2])).server_address)
    time.sleep(100000)
