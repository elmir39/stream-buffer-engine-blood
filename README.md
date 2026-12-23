# Stream Buffer

Stream Buffer plays live streams from Kick, Twitch, and YouTube, and saves them to disk while you watch. When you pause and come back, playback continues from the frame where you stopped. It doesn't jump to live.

It is a rewrite of [stream-buffer-engine](https://github.com/elmir39/stream-buffer-engine) in [Blood](https://github.com/anomalyco/blood).

![A paused stream, with the controls showing](docs/player.png)

## Install

You need macOS 15 or later on Apple Silicon.

1. Install the Xcode Command Line Tools with `xcode-select --install`.
2. Install [VLC](https://www.videolan.org/vlc/) in your Applications folder.
3. Install [yt-dlp](https://github.com/yt-dlp/yt-dlp) with `brew install yt-dlp`.
4. Install [Blood](https://github.com/anomalyco/blood#get-started). `package.blood` pins version 0.0.20.
5. Build and start the app:

	```sh
	blood build sbe.main -o dist/stream-buffer
	./dist/stream-buffer
	```

## Watch a stream

Paste a link such as `kick.com/someone` and press Return. You can also paste the address of an `.m3u8` playlist.

| Key | What it does |
|---|---|
| Space or K | Pause or play |
| Left, Right | Skip back or forward |
| Up, Down | Change the volume |
| M | Mute |
| L | Go live |
| F | Turn full screen on or off |
| Escape | Leave full screen, or close the settings |
| Command-comma | Open the settings |

## Change the settings

Select the gear icon. The app applies and saves each change right away.

| Setting | Choices | Default |
|---|---|---|
| Longest video to save | 10 min, 30 min, 1 hour, 2 hours, 4 hours, no limit | 1 hour |
| Highest quality | Best, 1080p, 720p, 480p, 360p | Best |
| Skip step | 5, 10, 15, or 30 seconds | 10 seconds |

An hour of 1080p video takes about 4 GB. If you stay paused for longer than the longest video to save, the app deletes the video at your place. It then moves you to the oldest video that it still has, and tells you.

The settings are in `~/Library/Application Support/stream-buffer/settings.json`. The saved video is in `~/Library/Caches/stream-buffer`, and the app deletes it when you quit. To keep both in another folder, set `STREAM_BUFFER_HOME` to that folder.

## Know the limits

- The app plays MPEG-TS streams. It shows a message for encrypted streams and for streams in fragmented MP4.
- Playback starts at segment boundaries, so a skip can land a few seconds away from the exact time.
- Blood's HTTP library supports only TLS 1.3 and IPv4. A server without them doesn't work.
- Blood is a pre-alpha language, and its TLS code is unaudited.

## Find your way in the code

| File | What it holds |
|---|---|
| `app.blood` | The state and rules of the app, without a window, player, or network |
| `timeline.blood` | The saved part of a stream, and what to download or delete next |
| `hls.blood` | The playlist parser |
| `engine.blood` | The background tasks that follow a playlist and download it |
| `view.blood` | The screens |
| `settings.blood` | The settings and where they are stored |
| `player.blood`, `vlc.c` | The connection to VLC. VLC calls back from its own threads, so this part is in C. |
| `main.blood` | The window and the main loop |
| `drive.blood` | Scripted runs for the end-to-end tests |

## Run the tests

The unit tests need only Blood:

```sh
blood test
```

The end-to-end tests need Python and `ffmpeg`. They start a local live stream, operate the built app with clicks and keys, and check what it plays:

```sh
python3 tests/e2e.py /tmp/shots
```

The tests save screenshots in the folder that you name. To run only some scenarios, add their names, such as `pause` or `flaky`.
