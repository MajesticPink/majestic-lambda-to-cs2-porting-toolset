# Majestic λ to CS2 Model Porting Toolset

A Blender add-on for mapping custom character rigs to the CS2 CT skeleton, preparing bone names and orientations, checking common compatibility issues, and exporting FBX or DMX.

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

## Languages

The add-on follows Blender's interface language. Enable interface translations in **Preferences → Interface → Translation**. It includes Georgian, French, Spanish, Russian, Japanese, Simplified Chinese, and Korean translations; English is the fallback.

## Publishing an update

Update the version in both `blender_manifest.toml` and `__init__.py`, then rebuild the extension package and repository index:

```powershell
.\build_extension_repo.bat "C:\path\to\blender.exe"
```

Commit and push the updated source, `docs` directory, and any generated versioned package. Blender users can then check the repository for updates instead of reinstalling a ZIP.

## Acknowledgements

- Oylsister — EnemyDowns
- Andrei and Otakku — cOLa TeaM
- Source2 ZE, especially gxp
- Toppi / PulseModel — `ag2proportion.exe`

## License

GPL-3.0-or-later. See the SPDX license identifier in `blender_manifest.toml` and the [GNU GPL v3](https://www.gnu.org/licenses/gpl-3.0.html) for the full terms.
