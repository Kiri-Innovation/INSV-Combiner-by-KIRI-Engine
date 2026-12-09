# KIRI INSV Combiner

Combine the two lens files from one Insta360 recording into a single `.insv` for [KIRI Engine Web](https://www.kiriengine.app/webapp/). The app runs locally and copies both video streams without re-encoding. Your originals stay untouched.

> **Gaussian splat quality**  
> Older Insta360 cameras may capture less detail and more noise than newer models, especially in low light. This can produce softer, less detailed Gaussian splats in KIRI Engine Web. The combiner preserves the recorded quality. It cannot recover detail the camera missed.

## Download

If there are no published releases yet, you can [build the app from source](BUILD.md) or watch this repository for releases.

1. Open [**Releases**](https://github.com/Kiri-Innovation/INSV-Combiner-by-KIRI-Engine/releases) and select the latest version.
2. Under **Assets**, download the app ZIP for your operating system. You can skip the **Source code** downloads.
3. On Windows, right-click the **Windows x64** ZIP, choose **Extract All**, then double-click the **KIRI INSV Combiner** `.exe` file in the extracted folder.

The app runs without installing Python or FFmpeg. Only download it from the KIRI Innovations release page. Windows may display a security warning for unsigned builds.

![KIRI INSV Combiner showing a matched pair and the two output modes](docs/combiner.png)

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

## How to use it

1. **Keep both originals together.** Leave the filenames unchanged. The pair should differ only by `_00_` and `_10_`, as in `VID_20240101_120000_00_001.insv` and `VID_20240101_120000_10_001.insv`.
2. **Drop either file into the app** or click **Choose files**. Check the camera and both filenames.
3. **Choose an output mode** below. Click **Combine files** and wait for verification. Allow about as much free space as the two originals combined.
4. **Click Show in folder.** The new file may have the same name as the `_00_` original. Use the file in the output folder.
5. **Upload only the combined INSV** to [KIRI Engine Web](https://www.kiriengine.app/webapp/) to create a Gaussian splat. The desktop app never uploads your footage.

## Which mode should I use?

| Mode | What it does | Default folder |
| --- | --- | --- |
| **Insta360 Studio · X5 tag** (default) | Labels the copy as an X5 so Studio can open it as one file. The original lens calibration stays intact. | `Combined - Studio` |
| **Original camera metadata** | Keeps the real camera model and camera metadata unchanged. Studio may ask for a second file. | `Combined` |

Both modes can be used with KIRI Engine. The X5 tag is an experimental Studio workaround. It does not improve image quality, and Studio may interpret the calibration differently. Check the stitching if you use Studio.

## Getting a better splat

Move the camera steadily around a still subject in good light. Capture it from different positions so KIRI Engine can estimate depth. Turning in place gives very little depth information. See [KIRI Engine’s 360° video guide](https://www.kiriengine.app/blog/kiri-engine-4.4-release) for upload guidance.

## Development and license

[Build from source](BUILD.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
