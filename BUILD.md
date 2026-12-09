# Build KIRI INSV Combiner

Use 64-bit Python 3.12 with Tk. Run the following from the repository root. The app uses the Python standard library for the video work and tkinterdnd2 for file drops.

## Windows x64

In PowerShell, create an isolated environment and install the pinned dependencies.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover
python app.py
```

Close the app, then run `./build.ps1`. The standalone executable appears in `dist`. For distribution include the MIT license, third-party notices and notice files alongside the executable.

## macOS development

The macOS build is experimental. Use a Tk-enabled Python 3.12 installation and Apple Command Line Tools on a Mac. Build with the architecture you want to test.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover
python app.py
```

Close the app, then run `bash build-macos.sh`. The app bundle appears in `dist`. The build uses local signing only. A public Developer ID signature and notarization are separate steps.

## How the files are combined

`combiner.py` copies the encoded media into a single container and rebuilds the movie index. Each lens remains a separate video track. `timing.py` checks shared timestamps and rejects conflicting tracks. If one lens has one extra final frame, the combiner retains it. Compatible duplicate audio and timed tracks use the longer matching recording.

`camera_info.py` handles the camera identification. Original mode copies the camera trailer unchanged. Studio mode changes the model field and any required size fields. The app stores the original container indexes and an interleaving map in a standard MP4 `free` box. Other remuxing tools can remove that data.

Before publishing an output, the app reads it back and checks its SHA-256 digest, track structure, encoded samples and expected camera trailer. It never replaces an existing file.

## Manual checks

Use your own matching lens pair in a writable folder. Confirm that both files are detected, both modes save to separate folders and cancelling leaves no partial output. Keep private recordings and camera metadata out of public issue reports. On macOS test the internal APFS drive first. Saving requires hard links and may fail on exFAT volumes.
