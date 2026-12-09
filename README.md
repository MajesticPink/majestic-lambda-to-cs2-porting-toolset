# Majestic λ to CS2 Model Porting Toolset

A Blender add-on designed to automate the porting process of custom CS2 models as much as possible.<br><br>
(Note: I've noticed that Deadlock models share CS2 bone architecture so technically you can accelerate your Blender workflow for deadlock as well!)

 Video tutorial:<br>
 [![meow](https://img.youtube.com/vi/fKv_9nbDUFw/hqdefault.jpg)](https://youtu.be/fKv_9nbDUFw)

## Features

automatic/manual bone mapping to batch rename required/optional bones to CS2 CT standard names (with possibility to append "_c" for older proportion trick). `1 click`<br><br>
automatic bone rotating and rolling with model pose awareness option for when custom models are in a different A, T or Y poses. `1 click`<br><br>
automatic total weight limiting to CS2's standard and shape key baking/removal at every export. Option to export in a CS2 friendly .FBX preset or .DMX binary 9, Modeldoc 22 format. `1 click`<br><br>
Warnings and suggestions for various events (like a missing required bone or model triangle count being > 35k).<br><br>
A "do all the steps" button.<br>

Essentially, reducing hours of work into ~3 clicks (or 1 singular click) = More time spent in workshop tools editor :'D

## Install from Blender's extension repository

The extension repository workflow requires Blender 4.2 or newer.

1. In Blender, open **Edit → Preferences → Get Extensions**.
2. Open the repositories menu and choose **Add Remote Repository**.
3. Add this repository index URL:

   `https://majesticpink.github.io/majestic-lambda-to-cs2-porting-toolset/index.json`

4. Search for **Majestic λ to CS2 Model Porting Toolset** and install it.
5. Use **Preferences → Get Extensions → Check for Updates** to receive published updates.

The add-on panel is in **3D Viewport → Sidebar (N) → λ to CS2**. The wizard is also available from **File → Export**.

## Blender 4.0 and 4.1

Blender's extension repository system starts with Blender 4.2. On Blender 4.0 or 4.1, download and extract this repository's source ZIP, then copy `majestic_λ_to_CS2_Porting_Toolset` into Blender's user `scripts/addons` directory (commonly `%APPDATA%\Blender Foundation\Blender\4.x\scripts\addons`). Restart Blender and enable the add-on under **Edit → Preferences → Add-ons**.

(This will be simplified with a legacy .zip file later, to allow "install from disk")

## Languages

The add-on follows Blender's interface language. Enable interface translations in **Preferences → Interface → Translation**. It includes:<br>
Georgian,<br>
French,<br>
Spanish,<br>
Russian,<br>
Japanese,<br>
Simplified Chinese,<br>
Korean,<br>
English (default and fallback).<br>

## Acknowledgements

- Oylsister from EnemyDowns
- Andrei and Otakku from cOLa-TeaM
- gxp from Source2 ZE
- Toppi for PulseModel
- The community

## License

GPL-3.0-or-later. See the SPDX license identifier in `blender_manifest.toml` and the [GNU GPL v3](https://www.gnu.org/licenses/gpl-3.0.html) for the full terms.
