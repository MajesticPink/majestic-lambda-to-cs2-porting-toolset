"""Export utilities: triangle polycount analyzer, CS2Ports FBX export, and Binary 9 / ModelDoc 22 DMX export."""

import os
from typing import Dict, List, Tuple
import bpy

from .reference_data import CS2_FBX_PRESET_SETTINGS, POLYCOUNT_WARN_TRIANGLES
from .rig_ops import get_armature_meshes


def evaluate_polycount(armature_obj) -> Tuple[int, List[Tuple[str, int]]]:
    """Compute evaluated triangle count across all meshes linked to armature_obj.

    Returns:
        (total_triangles, [(mesh_name, triangle_count), ...])
    """
    meshes = get_armature_meshes(armature_obj)
    if not meshes:
        return 0, []

    depsgraph = bpy.context.evaluated_depsgraph_get()
    per_mesh: List[Tuple[str, int]] = []
    total_tris = 0

    for obj in meshes:
        eval_obj = obj.evaluated_get(depsgraph)
        temp_mesh = None
        try:
            temp_mesh = eval_obj.to_mesh()
            if temp_mesh is None:
                continue
            temp_mesh.calc_loop_triangles()
            tris = len(temp_mesh.loop_triangles)
            per_mesh.append((obj.name, tris))
            total_tris += tris
        finally:
            if temp_mesh is not None:
                eval_obj.to_mesh_clear()

    return total_tris, per_mesh


def is_polycount_high(total_tris: int) -> bool:
    """Return True if triangle count exceeds the CS2 recommended limit (35k)."""
    return total_tris > POLYCOUNT_WARN_TRIANGLES


def is_dmx_exporter_available() -> bool:
    """Check whether Blender Source Tools (io_scene_valvesource) is installed and enabled."""
    return (
        hasattr(bpy.ops, "export_scene")
        and hasattr(bpy.ops.export_scene, "smd")
        and hasattr(bpy.context.scene, "vs")
    )


def get_default_export_path(armature_obj, ext: str = ".fbx") -> str:
    """Propose a sensible export path from current .blend filepath and armature/collection name."""
    blend_path = bpy.data.filepath
    if blend_path:
        base_dir = os.path.dirname(blend_path)
        stem = os.path.splitext(os.path.basename(blend_path))[0]
    else:
        base_dir = os.path.expanduser("~")
        stem = armature_obj.name if armature_obj else "cs2_character"

    # Prefer collection name if armature sits in a non-default, non-'cs2' collection
    if armature_obj:
        for col in armature_obj.users_collection:
            cname = col.name.lower()
            if cname not in ("scene collection", "cs2", "collection"):
                stem = f"{stem}_{col.name}" if blend_path else col.name
                break

    safe_stem = "".join(c if (c.isalnum() or c in "_-") else "_" for c in stem).strip("_") or "cs2_character"
    return os.path.join(base_dir, f"{safe_stem}{ext}")


def _ensure_objects_exportable(obj_names: List[str]) -> Dict[str, Tuple[bool, bool]]:
    """Temporarily unhide objects in viewport if hidden, returning previous (hide_viewport, hide_get) state."""
    prev_state: Dict[str, Tuple[bool, bool]] = {}
    for name in obj_names:
        obj = bpy.data.objects.get(name)
        if not obj:
            continue
        prev_state[name] = (obj.hide_viewport, obj.hide_get())
        if obj.hide_viewport:
            obj.hide_viewport = False
        if obj.hide_get():
            obj.hide_set(False)
    return prev_state


def _restore_object_visibility(prev_state: Dict[str, Tuple[bool, bool]]) -> None:
    for name, (hv, hg) in prev_state.items():
        obj = bpy.data.objects.get(name)
        if not obj:
            continue
        obj.hide_set(hg)
        obj.hide_viewport = hv


def prepare_meshes_for_cs2(armature_obj) -> Tuple[bool, str]:
    """Limit weights and bake/remove current shape-key mixes before every export."""
    meshes = get_armature_meshes(armature_obj)
    if not meshes:
        return False, f"No meshes linked to '{armature_obj.name if armature_obj else 'target'}'."

    mesh_names = [mesh.name for mesh in meshes]
    previous_active = bpy.context.view_layer.objects.active
    previous_active_name = previous_active.name if previous_active else None
    previous_mode = previous_active.mode if previous_active else "OBJECT"
    previous_selected_names = [obj.name for obj in bpy.context.selected_objects]
    previous_visibility = _ensure_objects_exportable(mesh_names)
    meshes_with_keys = 0
    current_mesh_name = ""

    try:
        if previous_active and previous_active.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")

        for mesh in meshes:
            current_mesh_name = mesh.name
            mesh.select_set(True)
            bpy.context.view_layer.objects.active = mesh
            bpy.context.view_layer.update()

            if mesh.data.shape_keys:
                result = bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
                if "FINISHED" not in result:
                    raise RuntimeError(f"Shape-key baking returned {result}")
                meshes_with_keys += 1

            result = bpy.ops.object.vertex_group_limit_total(limit=4)
            if "FINISHED" not in result:
                raise RuntimeError(f"Weight limiting returned {result}")
            mesh.select_set(False)

        return True, (
            f"Prepared {len(meshes)} mesh(es): limited weights to 4; "
            f"baked current shape-key values and removed keys on {meshes_with_keys} mesh(es)."
        )
    except Exception as exc:
        return False, (
            f"Pre-export mesh preparation failed on '{current_mesh_name}': {exc}. "
            "Meshes processed earlier in this operation may already have been changed."
        )
    finally:
        active = bpy.context.view_layer.objects.active
        if active and active.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")
        for name in previous_selected_names:
            obj = bpy.data.objects.get(name)
            if obj:
                obj.select_set(True)
        if previous_active_name:
            bpy.context.view_layer.objects.active = bpy.data.objects.get(previous_active_name)
        if previous_active_name and previous_mode != "OBJECT":
            bpy.ops.object.mode_set(mode=previous_mode)
        _restore_object_visibility(previous_visibility)


def export_fbx_cs2(armature_obj, filepath: str) -> Tuple[bool, str]:
    """Export target armature + linked meshes to FBX using CS2Ports preset settings."""
    if not armature_obj or armature_obj.type != "ARMATURE":
        return False, "No valid target armature selected."
    if not hasattr(bpy.ops.export_scene, "fbx"):
        return False, "Blender FBX exporter addon (io_scene_fbx) is not enabled."

    meshes = get_armature_meshes(armature_obj)
    if not meshes:
        return False, f"No meshes linked to '{armature_obj.name}'."

    abs_path = bpy.path.abspath(filepath)
    if not abs_path.lower().endswith(".fbx"):
        abs_path += ".fbx"
    os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)

    arm_name = armature_obj.name
    export_names = [arm_name] + [m.name for m in meshes]
    prev_active_name = bpy.context.view_layer.objects.active.name if bpy.context.view_layer.objects.active else None
    prev_selected_names = [o.name for o in bpy.context.selected_objects]
    prev_vis = _ensure_objects_exportable(export_names)

    try:
        if bpy.context.active_object and bpy.context.active_object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")

        bpy.ops.object.select_all(action="DESELECT")
        for name in export_names:
            obj = bpy.data.objects.get(name)
            if obj:
                obj.select_set(True)
        bpy.context.view_layer.objects.active = bpy.data.objects.get(arm_name)

        # Filter preset kwargs against current Blender FBX operator properties for version safety
        rna_props = {p.identifier for p in bpy.ops.export_scene.fbx.get_rna_type().properties}
        kwargs = {k: v for k, v in CS2_FBX_PRESET_SETTINGS.items() if k in rna_props}
        kwargs["filepath"] = abs_path
        kwargs["use_selection"] = True
        kwargs["use_visible"] = False
        kwargs["use_active_collection"] = False

        res = bpy.ops.export_scene.fbx(**kwargs)
        if "FINISHED" not in res:
            return False, f"FBX export returned {res}."
        return True, f"Exported FBX to {abs_path}"
    except Exception as exc:
        return False, f"FBX export failed: {exc}"
    finally:
        bpy.ops.object.select_all(action="DESELECT")
        for name in prev_selected_names:
            obj = bpy.data.objects.get(name)
            if obj:
                obj.select_set(True)
        if prev_active_name and prev_active_name in bpy.data.objects:
            bpy.context.view_layer.objects.active = bpy.data.objects[prev_active_name]
        _restore_object_visibility(prev_vis)


def export_dmx_cs2(armature_obj, filepath: str) -> Tuple[bool, str]:
    """Export target armature + linked meshes to DMX (Binary 9, ModelDoc 22) via Valve Source Tools."""
    if not is_dmx_exporter_available():
        return False, "Blender Source Tools (io_scene_valvesource) is not enabled."
    if not armature_obj or armature_obj.type != "ARMATURE":
        return False, "No valid target armature selected."

    meshes = get_armature_meshes(armature_obj)
    if not meshes:
        return False, f"No meshes linked to '{armature_obj.name}'."

    abs_path = bpy.path.abspath(filepath)
    if not abs_path.lower().endswith(".dmx"):
        abs_path += ".dmx"
    out_dir = os.path.dirname(abs_path) or "."
    os.makedirs(out_dir, exist_ok=True)
    tmp_col_name = os.path.splitext(os.path.basename(abs_path))[0]
    if not tmp_col_name:
        return False, "DMX export path must include a filename."

    scene = bpy.context.scene
    vs = scene.vs
    export_names = [armature_obj.name] + [m.name for m in meshes]
    prev_vis = _ensure_objects_exportable(export_names)

    # Save scene.vs state & object vs state by string name (export_scene.smd runs ops.ed.undo(),
    # which invalidates existing StructRNA pointers across the call!)
    saved_vs = {
        "export_path": vs.export_path,
        "export_format": vs.export_format,
        "dmx_encoding": vs.dmx_encoding,
        "dmx_format": vs.dmx_format,
        "up_axis": vs.up_axis,
        "use_kv2": vs.use_kv2,
        "qc_compile": vs.qc_compile,
        "engine_path": vs.engine_path,
    }
    saved_obj_vs: Dict[str, Tuple[bool, str]] = {}
    for name in export_names:
        obj = bpy.data.objects.get(name)
        if obj and hasattr(obj, "vs"):
            saved_obj_vs[name] = (obj.vs.export, obj.vs.subdir)

    conflicting_col = bpy.data.collections.get(tmp_col_name)
    reserved_col_name = None
    if conflicting_col:
        reserved_col_name = f"{tmp_col_name}_ml2cs2mpts_reserved"
        suffix = 1
        while reserved_col_name in bpy.data.collections:
            reserved_col_name = f"{tmp_col_name}_ml2cs2mpts_reserved_{suffix}"
            suffix += 1

    tmp_col = None
    dummy_export_item = False
    try:
        if conflicting_col:
            conflicting_col.name = reserved_col_name
        tmp_col = bpy.data.collections.new(tmp_col_name)
        scene.collection.children.link(tmp_col)

        if bpy.context.active_object and bpy.context.active_object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")

        for name in export_names:
            obj = bpy.data.objects.get(name)
            if obj:
                tmp_col.objects.link(obj)
                if hasattr(obj, "vs"):
                    obj.vs.export = True
                    obj.vs.subdir = ""

        if hasattr(tmp_col, "vs"):
            tmp_col.vs.mute = False
            tmp_col.vs.automerge = False

        vs.engine_path = ""
        vs.export_path = out_dir
        vs.export_format = "DMX"
        vs.dmx_encoding = "9"
        vs.dmx_format = "22_modeldoc"
        vs.up_axis = "Z"
        vs.use_kv2 = False
        vs.qc_compile = False

        # Ensure export_scene.smd.poll() passes if export_list was empty
        if len(vs.export_list) == 0:
            item = vs.export_list.add()
            item.collection = tmp_col
            item.ob_type = "COLLECTION"
            item.name = tmp_col.name
            dummy_export_item = True

        # Update Source Tools State so State.datamodelEncoding/Format reflect our scene.vs overrides
        try:
            import io_scene_valvesource.utils as vs_utils
            vs_utils.State.update_scene()
        except Exception:
            pass

        res = bpy.ops.export_scene.smd(collection=tmp_col_name)
        if "FINISHED" not in res:
            return False, f"DMX export returned {res}."

        if not os.path.exists(abs_path):
            return False, f"DMX exporter finished, but '{abs_path}' was not created."

        return True, f"Exported DMX (Binary 9 / ModelDoc 22) to {abs_path}"
    except Exception as exc:
        return False, f"DMX export failed: {exc}"
    finally:
        # Re-fetch fresh references after export_scene.smd's internal undo()
        cur_scene = bpy.context.scene
        cur_vs = cur_scene.vs
        if dummy_export_item and len(cur_vs.export_list) > 0:
            cur_vs.export_list.remove(len(cur_vs.export_list) - 1)

        for k, val in saved_vs.items():
            try:
                setattr(cur_vs, k, val)
            except Exception:
                pass

        cur_col = bpy.data.collections.get(tmp_col_name)
        for name in export_names:
            obj = bpy.data.objects.get(name)
            if not obj:
                continue
            if name in saved_obj_vs and hasattr(obj, "vs"):
                exp_flag, subdir = saved_obj_vs[name]
                obj.vs.export = exp_flag
                obj.vs.subdir = subdir
            if cur_col and obj.name in cur_col.objects:
                cur_col.objects.unlink(obj)

        if cur_col:
            if cur_col.name in cur_scene.collection.children:
                cur_scene.collection.children.unlink(cur_col)
            bpy.data.collections.remove(cur_col)
        if reserved_col_name:
            reserved_col = bpy.data.collections.get(reserved_col_name)
            if reserved_col:
                reserved_col.name = tmp_col_name
        _restore_object_visibility(prev_vis)
