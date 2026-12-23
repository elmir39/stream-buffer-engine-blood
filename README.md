# Stream Buffer

Stream Buffer plays live streams from Kick, Twitch, and YouTube, and saves them to disk while you watch. When you pause and come back, playback continues from the frame where you stopped. It doesn't jump to live.

It is especially useful for watch parties, such as a football match that you watch together with a streamer. You see the match on your own screen, and the streamer has to be at the same moment. Pause the stream until the two line up. The app then keeps that delay, where a normal player would jump back to live and lose it.

It is a rewrite of [stream-buffer-engine](https://github.com/elmir39/stream-buffer-engine) in [Blood](https://github.com/anomalyco/blood).

![A paused stream, with the controls showing](docs/player.png)

## Install

You need macOS 15 or later on Apple Silicon.

1. Install [VLC](https://www.videolan.org/vlc/) in your Applications folder.
2. Install [yt-dlp](https://github.com/yt-dlp/yt-dlp) with `brew install yt-dlp`. If you already have it, run `brew upgrade yt-dlp`. With an old version, YouTube stops sending video after about 30 seconds.
3. Download the zip file from the [latest release](https://github.com/elmir39/stream-buffer-engine-blood/releases/latest), open it, and move Stream Buffer to your Applications folder.
4. Open Stream Buffer. macOS blocks it the first time, because the app isn't signed with a paid Apple developer account. Close the message, go to System Settings > Privacy & Security, and click Open Anyway.

You need yt-dlp only for links to sites such as Kick, Twitch, and YouTube. Links to `.m3u8` playlists work without it.

### Build it yourself

1. Install the Xcode Command Line Tools with `xcode-select --install`. They include the C compiler that Blood needs.
2. Install VLC and yt-dlp as described above.
3. Install [Blood](https://github.com/anomalyco/blood#get-started). `package.blood` pins version 0.0.20.
4. Build and start the app:

	```sh
	blood build sbe.main -o dist/stream-buffer
	./dist/stream-buffer
	```

To make the zip file for a release, run `./package-mac.sh`.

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

## Line up with a streamer at a watch party

1. Open the streamer's link, and start the match on your TV or in another window.
2. Find a moment that you can see in both, such as the kick-off or the match clock.
3. If the streamer is ahead of your match, pause the stream. Press Space again when your match reaches the same moment.
4. If the streamer is behind your match, press Right to skip forward, or press L to go live. If the streamer is still behind, pause your match instead.

The controls show how far behind live you are. If you need to stop for a while, pause both and start both again.

Ad breaks and quality changes don't add to your delay. After one, the app plays about 10% faster for a few seconds until you are as far behind as before. If the server never sends part of the stream, the app moves past that part and tells you how long it was. Check that you still line up after that.

For the last second or two, use pause and not the arrow keys. A skip lands on the start of a segment, which is usually about 2 seconds long on Kick.

## Change the settings

Select the gear icon. The app applies and saves each change right away.

| Setting | Choices | Default |
|---|---|---|
| Longest video to save | 10 min, 30 min, 1 hour, 2 hours, 4 hours, no limit, or your own number of minutes up to 10080 | 1 hour |
| Highest quality | Best, 1080p, 720p, 480p, 360p | Best |
| Skip step | 5, 10, 15, or 30 seconds, or your own number of seconds up to 600 | 10 seconds |

To use your own number, type it in the **Other** field and press Return. Until then, nothing changes. Press Escape to cancel.

The limit counts saved video only, so time when your Mac slept or was offline doesn't use it up. For a recording, the app keeps only the part around your place.

An hour of 1080p video takes about 4 GB. If you stay paused for longer than the longest video to save, the app deletes the video at your place. It then moves you to the oldest video that it still has, and tells you.

The settings are in `~/Library/Application Support/stream-buffer/settings.json`. The saved video is in `~/Library/Caches/stream-buffer`. To keep both in another folder, set `STREAM_BUFFER_HOME` to that folder.

The app deletes the saved video when you quit, close the window, press Control-C, or close the terminal. After a force quit or a crash, the video stays until you next open the app, which then deletes it.

## Know the limits

- The app plays MPEG-TS streams. It shows a message for encrypted streams, for streams in fragmented MP4, and for streams that send their sound separately.
- Playback starts at segment boundaries, so a skip can land a few seconds away from the exact time.
- Blood's HTTP library supports only TLS 1.3 and IPv4. A server without them doesn't work.
- Blood is a pre-alpha language, and its TLS code is unaudited.

## Find your way in the code

| File | What it holds |
|---|---|
| `app.blood` | The state and rules of the app, without a window, player, or network |
| `timeline.blood` | The saved part of a stream, and what to download or delete next |
| `hls.blood` | The playlist parser |
| `storage.blood` | The folder for the saved video, and its removal |
| `engine.blood` | The background tasks that follow a playlist and download it |
| `view.blood` | The screens |
| `settings.blood` | The settings and where they are stored |
| `player.blood`, `vlc.c` | The connection to VLC. VLC calls back from its own threads, so this part is in C. |
| `main.blood` | The window and the main loop |
| `drive.blood` | Scripted runs for the end-to-end tests |
| `package-mac.sh` | Makes the Mac app and its zip file |
| `icon.swift` | Draws the app icon |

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

A second set plays streams from servers that misbehave, with outages, missing video, and jumps in the video clock:

```sh
python3 tests/trouble.py
```

Each set takes about a minute. To run the second set against another build, set `APP` to its path.

## License

[MIT](LICENSE)
