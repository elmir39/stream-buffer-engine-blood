"""Runs the built app against a pretend live stream, all scenarios at once.

    python3 tests/e2e.py [folder for screenshots] [scenario ...]

The app runs without a window or sound, but it is the real program: real downloads, real VLC,
real clicks on the real screen. Takes about 40 seconds.
"""
import contextlib, json, os, re, signal, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_server

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dist", "stream-buffer")
WATCH = "root/home/card/entry/watch"
BAR = "root/below/bar"
OPEN = "0.5 click root/home/card/entry/link\n0.6 type {url}\n0.7 click " + WATCH + "\n"


def near(a, b, by=0.6): return abs(a - b) <= by


def pause(s):
    # Space is pressed 0.1 s after the first of these, and the player needs a moment to stop.
    assert near(s[8]["pos"], s[9]["pos"], 0.5), "was slow to pause"
    assert near(s[9]["pos"], s[18]["pos"], 0.05), "moved while paused"
    assert near(s[22]["pos"], s[18]["pos"] + 3.9), "didn't go on from the same moment"
    assert s[9]["paused"] and not s[22]["live"] and s[25]["live"], "live state is wrong"


def switch(s):
    assert s[4]["quality"] == "720p" and s[4]["pos"] > 6, "first stream didn't play"
    assert s[14]["quality"] == "360p" and s[14]["pos"] > s[4]["pos"] + 8, "quality change broke playback"
    assert s[19]["quality"] == "" and s[19]["play"] == "running", "second stream didn't replace the first"
    assert s[19]["first"] == 0, "second stream kept the old timeline"


def flaky(s):
    assert s[7]["play"] == "running"
    assert s[17]["holding"], "should be waiting while the network is down"
    assert s[26]["pos"] > s[17]["pos"] + 1.5 and s[26]["stumbles"] == 0, "didn't recover"
    assert s[26]["pos"] < s[17]["pos"] + 9, "skipped video when it recovered"


def ends(s):
    assert s[31]["play"] == "finished" and near(s[31]["pos"], s[31]["end"]), "didn't reach the end"
    assert s[34]["play"] == "running" and s[34]["pos"] < 5, "replay didn't start over"


def video(s):
    assert s[3]["pos"] < 3 and s[3]["end"] == 40, "a recording should start at its beginning"
    assert near(s[6]["pos"], 22, 2.2), "the seek bar went to the wrong place"
    assert near(s[8]["pos"], s[6]["pos"] - 10 + 2, 2.5), "skip back went to the wrong place"
    assert s[9]["paused"] and near(s[11]["pos"], 32, 0.1) and s[11]["paused"], "seeking while paused should stay paused"


def limit(s):
    assert s[5]["paused"] and s[5]["pos"] < 2 and s[5]["first"] == 0, "deleted too early"
    assert 54 < s[24]["end"] - s[24]["first"] <= 62, "didn't stay at the limit"
    assert s[24]["pos"] >= s[24]["first"] > 5 and s[24]["paused"], "position is outside the saved video"
    assert s[29]["pos"] > s[24]["pos"] + 2 and s[29]["play"] == "running", "didn't go on after the limit"


def errors(s):
    assert s[1]["stage"] == "idle", "a bad link should be refused on the spot"
    assert s[7]["stage"].startswith("failed"), "a dead link should say so"
    assert s[11]["stage"] == "running" and s[11]["play"] == "running", "a good link after a bad one should play"


def keys(s):
    assert s[4]["pos"] > 6 and s[5]["paused"] and not s[6]["paused"], "clicking the video should pause and play"
    assert s[8]["home"] and s[8]["paused"] and s[10]["end"] > s[8]["end"] - 0.1, "it should keep saving on the first screen"
    assert not s[11]["home"] and near(s[11]["pos"], s[8]["pos"], 1.2), "coming back lost the place"


def own(s):
    assert s[8]["first"] == 0 and s[8]["saved"] >= s[5]["saved"], "a number still being typed deleted video"
    assert near(s[9]["pos"] - s[10]["pos"], 7 - 1, 2.1), "the typed step wasn't used"


# What settings.json should hold afterwards: the limit in minutes and the skip step in seconds.
SAVED = {"keys": (30, 5), "own": (45, 7)}

SCENARIOS = {
    "pause": (pause, "live", {}, OPEN + """
        5.1 shot play.png\n8 say\n8.1 key space\n9 say\n9.1 shot paused.png\n18 say\n18.1 key space
        19 shot resumed.png\n22 say\n22.1 wake\n22.3 click BAR/buttons/live\n25 say\n25.1 shot hidden.png\n25.2 quit"""),
    "switch": (switch, "master", {}, OPEN + """
        4 say\n4.05 wake\n4.2 click BAR/buttons/quality\n4.3 shot quality.png\n4.4 click root/below/quality_row/menu/q360
        14 say\n14.1 wake\n14.2 shot low.png\n14.3 click root/top/back\n14.4 shot kept.png
        14.5 click root/home/card/entry/link\n14.6 clear\n14.7 type {second}\n14.8 click WATCH\n19 say\n19.1 quit"""),
    "flaky": (flaky, "flaky", {}, OPEN + "7 say\n17 say\n17.1 shot waiting.png\n26 say\n26.1 quit"),
    "ends": (ends, "ends", {}, OPEN + "31 say\n31.1 shot finished.png\n31.2 click root/finished/card/replay\n34 say\n34.1 quit"),
    "video": (video, "video", {}, OPEN + """
        3 say\n3.1 wake\n3.2 at 0.5 BAR/seek\n5 shot recording.png\n6 say\n6.1 key left\n8 say\n8.1 key space\n9 say
        9.1 drag 0.8 BAR/seek\n10.5 shot seek_paused.png\n11 say\n11.1 quit"""),
    "limit": (limit, "long", {"keep_minutes": 1}, OPEN + """
        2 wake\n2.2 at 0 BAR/seek\n3 key space\n5 say\n24 say\n24.1 shot limit.png\n24.2 key space\n29 say\n29.1 quit"""),
    "errors": (errors, "missing", {}, """
        0.5 click root/home/card/entry/link\n0.6 type not a link\n0.7 click WATCH\n0.8 shot refused.png\n1 say
        1.1 clear\n1.15 click root/home/card/entry/link\n1.2 type {url}\n1.3 click WATCH\n1.4 shot finding.png\n7 say\n7.1 shot failed.png
        7.2 click root/failed/actions/other\n7.3 click root/home/card/entry/link\n7.4 clear\n7.5 type {second}\n7.6 key enter\n9 say\n11 say\n11.1 quit"""),
    "keys": (keys, "live", {}, OPEN + """
        4 say\n4.1 click root/video\n5 say\n5.1 click root/video\n6 say\n6.1 click root/top/settings\n6.5 shot settings.png
        6.6 click root/settings/middle/panel/keep/options/o30\n6.7 click root/settings/middle/panel/skip/options/o5\n6.8 shot settings2.png\n6.9 key escape
        7 key m\n7.1 key up\n7.2 key escape\n7.3 click root/top/back\n8 say\n10 say\n10.1 click root/home/card/current/return\n11 say\n11.1 quit"""),
    "own": (own, "live", {}, OPEN + """
        5 say\n5.02 wake\n5.1 click root/top/settings\n5.2 click PANEL/keep/options/own\n5.3 type 4\n5.5 shot typing.png\n5.6 type 5\n5.7 key enter\n5.9 shot applied.png
        6 click PANEL/keep/options/own\n6.1 type 9\n6.2 key escape\n6.4 shot cancelled.png\n6.5 click root/top/settings\n6.6 click PANEL/skip/options/own\n6.7 type 700\n6.9 shot refused_number.png
        7 key escape\n7.1 click root/top/settings\n7.2 click PANEL/skip/options/own\n7.3 type 7\n7.4 click PANEL/foot/done\n8 say\n9 say\n9.05 key left\n10 say\n10.1 quit"""),
}


def parse(text):
    out = {}
    for l in text.splitlines():
        m = re.match(r"([\d.]+) pos=", l)
        if not m: continue
        s = {}
        for k, v in re.findall(r"(\w+)=(\([^)]*\)|failed \(.*?\)|\S*)", l):
            s[k] = {"true": True, "false": False}.get(v, v)
            if k not in ("quality", "play", "stage", "field") and not isinstance(s[k], bool): s[k] = float(v)
        out[int(float(m[1]) + 0.05)] = s
    return out


@contextlib.contextmanager
def silent_home(settings={}):
    """A folder for one run of the app, with the sound off. The pretend stream has a steady tone."""
    with tempfile.TemporaryDirectory() as home:
        json.dump({"volume": 0, **settings}, open(f"{home}/settings.json", "w"))
        yield home


def run(name, port, shots, results):
    check, path, settings, script = SCENARIOS[name]
    url, second = (f"http://127.0.0.1:{port}/{p}.m3u8" for p in (path, "live"))
    script = script.replace("{url}", url).replace("{second}", second).replace("BAR", BAR).replace("PANEL", "root/settings/middle/panel").replace("WATCH", WATCH)
    script = re.sub(r"shot (\S+)", lambda m: f"shot {shots}/{m[1]}", script)
    with silent_home(settings) as home:
        open(f"{home}/script", "w").write(script)
        try:
            r = subprocess.run([APP, "--script", f"{home}/script"], env={**os.environ, "STREAM_BUFFER_HOME": home},
                               capture_output=True, text=True, timeout=100)
            said = parse(r.stderr)
            fails = [l for l in r.stderr.splitlines() if l.startswith("FAIL")]
            assert r.returncode == 0 and not fails, f"exit {r.returncode} {fails} {r.stderr[-800:]}"
            assert os.listdir(f"{home}/videos") == [], "video was left behind"
            check(said)
            if name in SAVED:
                kept = json.load(open(f"{home}/settings.json"))
                assert (kept["keep_minutes"], kept["skip_seconds"]) == SAVED[name], f"settings weren't saved: {kept}"
            results[name] = "ok"
        except (AssertionError, KeyError, subprocess.TimeoutExpired) as e:
            results[name] = f"FAILED {e!r}\n" + "\n".join(f"    {k}: {v}" for k, v in (said if "said" in locals() else {}).items())


def files(home): return [f for _, _, names in os.walk(f"{home}/videos") for f in names]


def exits(how, port, _, results):
    """Ends the app while it is saving, and checks that the video is gone."""
    name = f"exit by {how.name}"
    with silent_home() as home:
        env = {**os.environ, "STREAM_BUFFER_HOME": home}
        def start(script):
            open(f"{home}/script", "w").write(script)
            return subprocess.Popen([APP, "--script", f"{home}/script"], env=env, stderr=subprocess.DEVNULL)
        app = start(OPEN.replace("{url}", f"http://127.0.0.1:{port}/live.m3u8") + "60 quit")
        time.sleep(5)
        try:
            assert len(files(home)) > 3, "nothing was saved"
            app.send_signal(how)
            app.wait(10)
            if how == signal.SIGKILL:
                # Another program may have the old process number by the next start. This one stands in for it.
                for f in os.listdir(f"{home}/videos"):
                    os.rename(f"{home}/videos/{f}", f"{home}/videos/{f.replace(str(app.pid), str(os.getpid()))}")
                assert start("1 quit").wait(10) == 0
            assert os.listdir(f"{home}/videos") == [], f"left behind: {os.listdir(home + '/videos')}"
            results[name] = "ok"
        except (AssertionError, subprocess.TimeoutExpired) as e:
            app.kill()
            results[name] = f"FAILED {e!r}"


def burst(part, port, _, results):
    """Quits at many moments while files are landing on disk as fast as they can."""
    left = []
    for i in range(10):
        with silent_home() as home:
            open(f"{home}/script", "w").write(OPEN.replace("{url}", f"http://127.0.0.1:{port}/video.m3u8") + f"{0.85 + 0.01 * (4 * i + part):.2f} quit")
            subprocess.run([APP, "--script", f"{home}/script"], env={**os.environ, "STREAM_BUFFER_HOME": home}, stderr=subprocess.DEVNULL, timeout=20)
            left += os.listdir(f"{home}/videos")
    results[f"quitting mid-download {part + 1}"] = f"FAILED left behind: {left}" if left else "ok"


if __name__ == "__main__":
    shots = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp()
    os.makedirs(shots, exist_ok=True)
    media = os.path.join(tempfile.gettempdir(), "stream-buffer-test-media")
    if not os.path.exists(f"{media}/lo59.ts"):
        os.makedirs(media, exist_ok=True)
        live_server.make(media)
    results, jobs = {}, []
    ways_out = [signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGKILL]
    for name in sys.argv[2:] or [*SCENARIOS, "exits"]:
        for test, what in [(exits, how) for how in ways_out] + [(burst, part) for part in range(4)] if name == "exits" else [(run, name)]:
            port = live_server.serve(media).server_address[1]
            jobs.append(threading.Thread(target=test, args=(what, port, shots, results)))
            jobs[-1].start()
    [j.join() for j in jobs]
    for name, r in results.items(): print(f"{name}: {r}")
    print("screenshots in", shots)
    sys.exit(any(r != "ok" for r in results.values()))
