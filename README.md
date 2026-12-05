# Mellon

A native macOS app for turning lecture audio into searchable notes. Record the Mac’s audio through BlackHole, follow timestamped text in a compact floating window, and revisit saved sessions in History.

## Requirements

- Apple Silicon Mac, macOS 26 or newer
- BlackHole 2ch installed as an audio device
- A Python 3.12 environment set up by the included backend installer
- Internet access for the initial dependencies and Whisper model download. Transcription runs on the Mac; Mellon does not upload recordings.

## Install from a release

Unzip the release, move **Mellon.app** into Applications, and run **Install Backend.command** once from the extracted folder. Keep the adjacent requirements file with the installer. If macOS prompts for audio input permission, grant it to let Mellon read BlackHole. The app is locally signed, not notarized. macOS may display a security warning; proceed only if you trust the copy. A SHA-256 checksum is provided alongside the archive.

## Record

1. Select the output you normally use in **System Settings → Sound → Output** before starting your first session.
2. Open Mellon, enter a title, and click **Start recording**. Start playback after Mellon says recording has started.
3. Choose **Compact** to keep the live transcript in a smaller window, or use **History** to find earlier Mellon sessions.
4. Click **Stop and save**. The normal playback output is restored as the capture stops, while Mellon finishes transcribing pending audio.

Mellon restores the output that was selected when the session began. It does not guess another output if BlackHole was already selected, and it does not overwrite a manual output change you make during recording. Audio routed to BlackHole does not play audibly through your speakers or headphones. Force Quit, a crash or a power loss can prevent restoration. If that happens, select your usual device in **System Settings → Sound → Output**. Record only content you’re allowed to capture.

**Desktop widget:** If macOS shows Mellon under **Edit Widgets**, choose the medium or large layout for the New, Live, and Stop shortcuts. These open or control the app; the title field and live transcript stay in the app rather than the widget.

## Files and privacy

Mellon saves recordings under `~/Library/Application Support/Mellon/recordings/`. Each session has a local WAV file and a timestamped text transcript. No personal recordings, model weights, or virtual environments are included in this repository or release.

## Build from source

Install Xcode and finish its initial setup. Then run:

```sh
./scripts/setup.sh
./scripts/build.sh
```

The build produces a locally signed `dist/Mellon.app`, a release ZIP, and its SHA-256 checksum. Builds use the system Swift toolchain and require Xcode for the WidgetKit extension. Run the simulated audio routing and shutdown tests after setup:

```sh
./scripts/test.sh
```

The tests do not activate an audio device or download the speech model. To verify the end-to-end route on a real Mac, select your normal output, start a short recording with audio you can capture, then stop and check that the original output returns before the last transcript block finishes.
