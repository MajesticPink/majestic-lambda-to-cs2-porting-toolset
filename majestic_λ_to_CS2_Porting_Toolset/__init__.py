"""Majestic λ to CS2 Model Porting Toolset — Blender addon for converting custom model rigs to CS2 CT standard."""

bl_info = {
    "name": "Majestic λ to CS2 Model Porting Toolset",
    "author": "Majestic Pink",
    "version": (1, 0, 1),
    "blender": (4, 0, 0),
    "location": "3D Viewport > Sidebar (N) > λ to CS2 | File > Export > Majestic λ to CS2",
    "description": (
        "Designed to minimize manual work when preparing custom character rigs for CS2 CT exports. "
        "Includes automatic mapping of custom bones to known CT bones; a searchable table for "
        "manual mapping, with required and optional bones; bone renaming while preserving hierarchy "
        "and weights; pose-aware orientation and roll tools; compatibility and quality-of-life "
        "checks; and FBX export with a CS2 preset or optional DMX export through SourceTool. "
        "The interface includes seven translations, with English as the fallback."
    ),
    "category": "Rigging",
}

import importlib
import sys

_SUBMODULES = ("reference_data", "bone_matcher", "rig_ops", "export_ops", "translations", "ui")

for _name in _SUBMODULES:
    _full = f"{__name__}.{_name}"
    if _full in sys.modules:
        importlib.reload(sys.modules[_full])

from . import translations, ui  # noqa: E402


def register():
    translations.register()
    try:
        ui.register()
    except Exception:
        translations.unregister()
        raise


def unregister():
    try:
        ui.unregister()
    finally:
        translations.unregister()


if __name__ == "__main__":
    register()
