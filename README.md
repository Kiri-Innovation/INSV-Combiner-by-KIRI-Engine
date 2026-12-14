# KIRI INSV Combiner

Combine paired Insta360 lens files into one INSV for [KIRI Engine Web](https://www.kiriengine.app/webapp/) without re-encoding.

## 🌐 [Launch INSV Combiner in your browser](https://kiri-insv-combiner-web.pages.dev/)

**No installation required. No uploads.** Your browser combines the files locally on your device and leaves the originals untouched.

[![Open KIRI INSV Combiner in your browser. The preview shows where to drop both lens files and choose an output mode.](docs/combiner-web.png)](https://kiri-insv-combiner-web.pages.dev/)

Working with a large recording? You can also [**download the desktop app for Windows or macOS**](https://github.com/Kiri-Innovation/INSV-Combiner-by-KIRI-Engine/releases).

> **Gaussian splat quality**
>
> Older Insta360 cameras may capture less detail and more noise than newer models, especially in low light. This can produce softer, less detailed Gaussian splats in KIRI Engine Web. The combiner preserves the recorded quality. It cannot recover detail the camera missed.

## How to use it

Use the two original files from the same recording. Their names should differ only by the lens number, as in `VID_20240101_120000_00_001.insv` and `VID_20240101_120000_10_001.insv`. Allow at least as much free space as both files combined.

1. **Select your files.**
   - [In your browser](https://kiri-insv-combiner-web.pages.dev/), drop **both** lens files onto the page or select them with **Choose files**.
   - In the [desktop app](#desktop-application), keep both files in the same folder. Drop **either** file into the app and it will find the other one.
2. **Choose an [output mode](#which-mode-should-i-use)** and click **Combine files**.
3. **Find the combined file.** In your browser, keep the tab open until verification and download finish. On desktop, click **Show in folder**. The new file may have the same name as the original `_00_` file.
4. **To create a Gaussian splat**, upload only the combined INSV to [KIRI Engine Web](https://www.kiriengine.app/webapp/). This upload is separate from the local combining step.

## Supported cameras

The combiner works with 360° recordings saved as two original INSV lens files.

- Insta360 X3
- Insta360 ONE RS (360° recordings)

## Potentially compatible cameras

The following cameras also produce paired INSV files in certain recording modes and may work with the app. Compatibility has not yet been verified.

- Insta360 ONE X
- Insta360 ONE X2
- Insta360 ONE R (360 Mod)
- Insta360 ONE RS 1-Inch 360 Edition

*If you successfully use the app with an unverified camera, please let us know through GitHub Issues. Include your camera model, recording mode and resolution.*

If your camera already produces one INSV, skip the combiner. The app cannot join consecutive clips, replace a missing lens file or use an LRV preview.

## Which mode should I use?

| Mode | What it does | Desktop output folder |
| --- | --- | --- |
| **Insta360 Studio · X5 tag** (default) | Labels the copy as an X5 to help Insta360 Studio open it as a single file. The original lens calibration stays intact. | `Combined - Studio` |
| **Original camera metadata** | Keeps the real camera model and camera metadata unchanged. Insta360 Studio may ask for a second file. | `Combined` |

Both modes work with KIRI Engine Web. The X5 tag is an experimental workaround for Insta360 Studio. It does not improve image quality. Check the stitching after import because Insta360 Studio may interpret the lens calibration differently.

## Getting a better splat

Move the camera steadily around a still subject in good light. Capture it from different positions so KIRI Engine can estimate depth. Turning in place gives very little depth information.

Watch the KIRI Engine tutorial [How to Turn 360 Video Into Gaussian Splatting](https://youtu.be/H58JnTStfT8?si=v_ripk21kQa37R6m).

## Desktop application

If your browser runs out of memory on a large recording, try the desktop app. Open [**Releases**](https://github.com/Kiri-Innovation/INSV-Combiner-by-KIRI-Engine/releases) and select the latest version. Under **Assets**, choose the app ZIP for your computer. You can skip the **Source code** downloads.

| Computer | How to open the app |
| --- | --- |
| **Windows x64** | Right-click the Windows ZIP, choose **Extract All**, then double-click the **KIRI INSV Combiner** `.exe` in the extracted folder. |
| **Mac with Apple Silicon (M-series)** | Double-click the macOS ZIP in Finder, then drag **KIRI INSV Combiner** into **Applications**. This download does not run on Intel Macs. |

The downloaded app runs without installing Python or FFmpeg. You can also [build the app from source](BUILD.md).

### Before you open the app

- **Windows** may show a security warning because the executable is unsigned.
- **macOS** may block the app because it has no Apple Developer ID signature or notarization. See [Apple’s guidance on opening downloaded apps](https://support.apple.com/en-us/102445).
- **Mac version number** — Finder may show `0.0.0`. Check the top-right corner of the app window for the actual version.

![KIRI INSV Combiner desktop app showing a matched pair and the two output modes](docs/combiner.png)

## Development and license

[Build from source](BUILD.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
