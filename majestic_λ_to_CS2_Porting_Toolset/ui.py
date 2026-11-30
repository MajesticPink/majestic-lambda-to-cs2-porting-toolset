"""Blender UI: PropertyGroups, filtered UIList table, Viewport N-Panel, Modal Wizard Popup, and Operators."""

import os
import re
from typing import Dict, List, Set, Tuple
import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from .bone_matcher import (
    analyze_missing_bones,
    auto_match_bones,
    find_non_ascii_bones,
    get_final_ct_name,
    opposite_side_name,
)
from .export_ops import (
    evaluate_polycount,
    export_dmx_cs2,
    export_fbx_cs2,
    get_default_export_path,
    is_dmx_exporter_available,
    is_polycount_high,
    prepare_meshes_for_cs2,
)
from .reference_data import (
    CATEGORIES,
    CT_BONE_SPECS,
    CT_SPEC_BY_NAME,
    POLYCOUNT_WARN_TRIANGLES,
)
from .rig_ops import (
    FACING_DIRECTIONS,
    add_missing_reference_bones,
    auto_pose_to_ct_apose,
    match_ct_height,
    get_armature_meshes,
    orient_bones_to_cs2,
    rename_bones_and_weights,
    rotate_armature_to_front,
)
from .translations import format_text


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _poll_armature(self, obj) -> bool:
    return obj is not None and obj.type == "ARMATURE"


def _find_default_target_armature(context) -> bpy.types.Object | None:
    """Pick active armature or first armature outside the 'cs2' reference collection."""
    active = context.active_object
    if active and active.type == "ARMATURE":
        in_cs2 = any(c.name.lower() == "cs2" for c in active.users_collection)
        if not in_cs2:
            return active

    candidates = [o for o in context.scene.objects if o.type == "ARMATURE"]
    for obj in candidates:
        if not any(c.name.lower() == "cs2" for c in obj.users_collection):
            return obj
    return candidates[0] if candidates else None


def _ensure_mapping_rows(props) -> None:
    """Ensure props.mappings has an entry for every bone in CT_BONE_SPECS."""
    existing = {item.ct_name: item for item in props.mappings}
    if len(existing) == len(CT_BONE_SPECS) and all(s.name in existing for s in CT_BONE_SPECS):
        return

    saved = {
        name: (item.source_bone, item.user_optional)
        for name, item in existing.items()
    }
    props.mappings.clear()
    for spec in CT_BONE_SPECS:
        row = props.mappings.add()
        row.ct_name = spec.name
        row.category = spec.category
        row.required = spec.required
        if spec.name in saved:
            row.source_bone, row.user_optional = saved[spec.name]
        else:
            row.source_bone = ""
            row.user_optional = not spec.required


def _build_final_name_fn(props):
    def _fn(ct_name: str) -> str:
        return get_final_ct_name(
            ct_name,
            use_c_suffix=props.use_c_suffix,
            c_spine_head=props.c_spine_head,
            c_arms=props.c_arms,
            c_legs=props.c_legs,
            use_short_neck_head_c=props.use_short_neck_head_c,
        )
    return _fn


def _build_bone_lookup(props, arm_obj) -> Dict[str, str]:
    """Return {canonical_ct_name: actual_bone_name_on_armature} from mappings or current names."""
    lookup: Dict[str, str] = {}
    if not arm_obj or arm_obj.type != "ARMATURE":
        return lookup

    bones = arm_obj.data.bones
    lower_map = {b.name.lower(): b.name for b in bones}
    final_fn = _build_final_name_fn(props)

    for row in props.mappings:
        # Check mapped source_bone first, then final CT name, then canonical CT name
        for cand in (row.source_bone, final_fn(row.ct_name), row.ct_name):
            if cand and cand in bones:
                lookup[row.ct_name] = cand
                break
            if cand and cand.lower() in lower_map:
                lookup[row.ct_name] = lower_map[cand.lower()]
                break
        else:
            spec = CT_SPEC_BY_NAME.get(row.ct_name)
            if spec and spec.short_c_name and spec.short_c_name.lower() in lower_map:
                lookup[row.ct_name] = lower_map[spec.short_c_name.lower()]
    return lookup


def _opposite_ct_bone_name(ct_name: str) -> str:
    match = re.search(r"_(L|R)(?=_|$)", ct_name)
    if not match:
        return ""
    opposite = "R" if match.group(1) == "L" else "L"
    return f"{ct_name[:match.start(1)]}{opposite}{ct_name[match.end(1):]}"


def _on_mapping_source_changed(self, context) -> None:
    """Fill an empty opposite-side mapping when its exact source bone exists."""
    if not self.source_bone or not self.ct_name:
        return
    scene = getattr(context, "scene", None)
    props = getattr(scene, "ml2cs2mpts", None) if scene else None
    arm = props.target_armature if props else None
    opposite_ct = _opposite_ct_bone_name(self.ct_name)
    if not arm or not opposite_ct:
        return

    opposite_row = next((row for row in props.mappings if row.ct_name == opposite_ct), None)
    if not opposite_row or opposite_row.source_bone:
        return

    candidate = opposite_side_name(self.source_bone)
    if not candidate:
        return
    available = {bone.name.lower(): bone.name for bone in arm.data.bones}
    candidate = available.get(candidate.lower(), "")
    if not candidate:
        return
    if any(
        row.ct_name != opposite_ct and row.source_bone == candidate
        for row in props.mappings
    ):
        return
    opposite_row.source_bone = candidate


def _ensure_height_mesh_rows(props) -> None:
    """Keep the per-object height inclusion list in sync with the target armature."""
    arm = props.target_armature
    meshes = get_armature_meshes(arm) if arm and arm.type == "ARMATURE" else []
    saved = {item.mesh_name: item.include for item in props.height_meshes}
    available = {mesh.name for mesh in meshes}
    for index in reversed(range(len(props.height_meshes))):
        if props.height_meshes[index].mesh_name not in available:
            props.height_meshes.remove(index)
    existing = {item.mesh_name for item in props.height_meshes}
    for mesh in meshes:
        if mesh.name in existing:
            continue
        item = props.height_meshes.add()
        item.mesh_name = mesh.name
        item.include = saved.get(mesh.name, True)


def _refresh_cached_stats(props) -> None:
    arm = props.target_armature
    if not arm or arm.type != "ARMATURE":
        props.cached_triangles = 0
        props.cached_non_ascii_count = 0
        return
    tris, _ = evaluate_polycount(arm)
    props.cached_triangles = tris
    mapped_sources = {r.source_bone for r in props.mappings if r.source_bone}
    props.cached_non_ascii_count = len(find_non_ascii_bones(arm, mapped_sources))


def _draw_wrapped_label(layout, text: str, icon: str = "NONE", width_chars: int = 52) -> None:
    """Wrap long messages into multiple Blender label lines so nothing gets truncated."""
    import textwrap
    lines = textwrap.wrap(text, width=width_chars) or [text]
    for i, line in enumerate(lines):
        layout.label(text=line, icon=icon if i == 0 else "BLANK1")


def _on_armature_changed(self, context) -> None:
    _ensure_mapping_rows(self)
    _ensure_height_mesh_rows(self)
    arm = self.target_armature
    if arm and arm.type == "ARMATURE":
        guessed = auto_match_bones(arm)
        for row in self.mappings:
            row.source_bone = guessed.get(row.ct_name, "")
        ext = ".dmx" if self.export_format == "DMX" else ".fbx"
        self.export_path = get_default_export_path(arm, ext=ext)
        _refresh_cached_stats(self)


def _on_export_format_changed(self, context) -> None:
    ext = ".dmx" if self.export_format == "DMX" else ".fbx"
    if self.export_path:
        stem, _ = os.path.splitext(self.export_path)
        self.export_path = f"{stem}{ext}"
    else:
        self.export_path = get_default_export_path(self.target_armature, ext=ext)


# ---------------------------------------------------------------------------
# PropertyGroups
# ---------------------------------------------------------------------------

class ML2CS2MPTSMappingItem(bpy.types.PropertyGroup):
    ct_name: StringProperty(name="CS2 CT Bone")
    source_bone: StringProperty(name="Model Bone", update=_on_mapping_source_changed)
    user_optional: BoolProperty(
        name="Optional / Skip",
        description="Treat this CT bone as optional (suppress missing warning if unmapped)",
        default=False,
    )
    category: StringProperty(name="Category")
    required: BoolProperty(name="Required", default=False)


class ML2CS2MPTSHeightMeshItem(bpy.types.PropertyGroup):
    mesh_name: StringProperty(name="Mesh")
    include: BoolProperty(
        name="Use for Height",
        description="Include this mesh's bounds when matching the CT height",
        default=True,
    )


class ML2CS2MPTSProperties(bpy.types.PropertyGroup):
    target_armature: PointerProperty(
        name="Target Armature",
        description="Armature of the custom character model to convert for CS2",
        type=bpy.types.Object,
        poll=_poll_armature,
        update=_on_armature_changed,
    )
    mappings: CollectionProperty(type=ML2CS2MPTSMappingItem)
    height_meshes: CollectionProperty(type=ML2CS2MPTSHeightMeshItem)
    active_mapping_index: IntProperty(name="Active Row", default=0)

    category_filter: EnumProperty(
        name="Filter",
        items=CATEGORIES,
        default="ALL",
    )
    search_filter: StringProperty(
        name="Search",
        description="Filter CT or mapped bone names",
        default="",
    )

    facing_direction: EnumProperty(
        name="Model Facing",
        description="Direction the custom character currently faces in Blender world space",
        items=FACING_DIRECTIONS,
        default="-Y",
    )

    # Naming & _c appendage options
    use_c_suffix: BoolProperty(
        name="Append '_c' (Proportion Trick)",
        description="Append '_c' suffix to mapped CT bones for legacy proportion trick compatibility",
        default=False,
    )
    c_spine_head: BoolProperty(name="Spine & Head (_c)", default=True)
    c_arms: BoolProperty(name="Arms & Fingers (_c)", default=True)
    c_legs: BoolProperty(name="Legs (_c)", default=True)
    use_short_neck_head_c: BoolProperty(
        name="Use neck_c / head_c (Legacy Short)",
        description="Use neck_c and head_c instead of neck_0_c and head_0_c",
        default=False,
    )
    rename_non_ascii: BoolProperty(
        name="Sanitize Non-ASCII Extra Bones",
        description="Rename unmapped non-English bones (e.g. Chinese/Japanese) and their vertex groups to safe ASCII",
        default=True,
    )

    # Missing reference bones
    add_root_motion: BoolProperty(
        name="Add root_motion",
        description="Create root_motion bone if missing and parent pelvis under it",
        default=True,
    )
    add_wpn_bones: BoolProperty(
        name="Add wpnPivot & wpn",
        description="Create wpnPivot and wpn helper bones if missing",
        default=True,
    )
    add_jiggle_primary: BoolProperty(
        name="Add jiggle_primary",
        description="Create jiggle_primary gun sling bone on spine_3 if missing",
        default=True,
    )
    add_head_twist: BoolProperty(
        name="Add head_0_TWIST",
        description="Create optional head_0_TWIST bone if missing",
        default=False,
    )
    add_scapulae: BoolProperty(
        name="Add scapula_L / scapula_R",
        description="Create optional scapula bones if missing",
        default=False,
    )

    # Pose & orientation
    pose_aware_orient: BoolProperty(
        name="Pose-Aware Orientation (Simulated Reference)",
        description="Adapt CT axis orientations to your character's current pose (A/T/Y pose) instead of forcing raw A-pose angles",
        default=True,
    )
    auto_pose_apply_rest: BoolProperty(
        name="Apply Pose as Rest Pose",
        description="Apply Armature modifiers and bake the A-pose into mesh/rest pose (fails safely if Shape Keys exist)",
        default=True,
    )

    # Export
    export_format: EnumProperty(
        name="Format",
        items=[
            ("FBX", ".fbx (CS2Ports Preset)", "Export FBX using built-in CS2Ports settings"),
            ("DMX", ".dmx (Binary 9 / ModelDoc 22)", "Export DMX via Blender Source Tools (requires io_scene_valvesource)"),
        ],
        default="FBX",
        update=_on_export_format_changed,
    )
    export_path: StringProperty(
        name="Export Path",
        description="Target file path for exported FBX or DMX",
        subtype="FILE_PATH",
        default="",
    )

    # Cached stats
    cached_triangles: IntProperty(name="Triangle Count", default=0)
    cached_non_ascii_count: IntProperty(name="Non-ASCII Bones", default=0)
    last_status: StringProperty(name="Status", default="")


# ---------------------------------------------------------------------------
# UIList Table
# ---------------------------------------------------------------------------

class ML2CS2MPTS_UL_mapping_list(bpy.types.UIList):
    """Table row renderer for CS2 CT <-> Model Bone mapping with search autocomplete & eyedropper."""

    def filter_items(self, context, data, propname):
        props = context.scene.ml2cs2mpts
        items = getattr(data, propname)
        flt_flags = [self.bitflag_filter_item] * len(items)
        q = props.search_filter.strip().lower()
        cat = props.category_filter

        for i, item in enumerate(items):
            show = True
            if cat == "REQUIRED":
                show = item.required
            elif cat != "ALL":
                show = (item.category == cat)

            if show and q:
                show = (q in item.ct_name.lower()) or (q in item.source_bone.lower())

            if not show:
                flt_flags[i] = 0

        return flt_flags, []

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        props = context.scene.ml2cs2mpts
        arm = props.target_armature

        if self.layout_type in {"DEFAULT", "COMPACT"}:
            row = layout.row(align=True)

            # Status icon
            if item.source_bone:
                st_icon = "CHECKMARK"
            elif item.required and not item.user_optional:
                st_icon = "ERROR"
            else:
                st_icon = "RADIOBUT_OFF"

            left = row.split(factor=0.40, align=True)
            lbl = left.row(align=True)
            lbl.label(text=item.ct_name, icon=st_icon)

            right = left.row(align=True)
            if arm and arm.type == "ARMATURE":
                right.prop_search(item, "source_bone", arm.data, "bones", text="", icon="BONE_DATA")
            else:
                right.prop(item, "source_bone", text="", icon="BONE_DATA")

            pick_op = right.operator("ml2cs2mpts.pick_active_bone", text="", icon="EYEDROPPER")
            pick_op.row_index = index

            clr_op = right.operator("ml2cs2mpts.clear_row", text="", icon="X")
            clr_op.row_index = index

            opt_icon = "UNLOCKED" if item.user_optional else "LOCKED"
            right.prop(item, "user_optional", text="", icon=opt_icon, toggle=True)
        elif self.layout_type == "GRID":
            layout.alignment = "CENTER"
            layout.label(text=item.ct_name)


# ---------------------------------------------------------------------------
# Core Pipeline Execution Helpers
# ---------------------------------------------------------------------------

def _execute_rename_and_refs(props) -> Tuple[bool, List[str]]:
    """Run bone renaming, non-ASCII extra renaming, and missing reference bone creation."""
    arm = props.target_armature
    if not arm or arm.type != "ARMATURE":
        return False, ["Select a valid Target Armature first."]

    _ensure_mapping_rows(props)
    source_targets: Dict[str, List[str]] = {}
    for row in props.mappings:
        if row.source_bone:
            source_targets.setdefault(row.source_bone, []).append(row.ct_name)
    duplicates = {
        source: targets
        for source, targets in source_targets.items()
        if len(targets) > 1
    }
    if duplicates:
        conflicts = "; ".join(
            f"'{source}' is assigned to {', '.join(targets)}"
            for source, targets in duplicates.items()
        )
        return False, [
            f"Each model bone can map to only one CS2 bone: {conflicts}. "
            "For a split spine, duplicate the source bone and its weights first."
        ]

    final_fn = _build_final_name_fn(props)
    messages: List[str] = []

    rename_map: Dict[str, str] = {}
    mapped_sources: Set[str] = set()
    for row in props.mappings:
        if row.source_bone:
            mapped_sources.add(row.source_bone)
            target_name = final_fn(row.ct_name)
            if row.source_bone != target_name:
                rename_map[row.source_bone] = target_name

    # Optional non-ASCII sanitization on unmapped bones
    if props.rename_non_ascii:
        non_ascii_pairs = find_non_ascii_bones(arm, mapped_sources)
        for old_b, new_b in non_ascii_pairs:
            rename_map[old_b] = new_b
        if non_ascii_pairs:
            messages.append(f"Sanitized {len(non_ascii_pairs)} non-ASCII extra bone(s).")

    renamed_count, warn_list = rename_bones_and_weights(arm, rename_map)
    messages.extend(warn_list)
    messages.append(f"Renamed {renamed_count} bone(s) (weights & hierarchy preserved).")

    # Update row.source_bone to reflect the new names so lookup stays synced
    for row in props.mappings:
        if row.source_bone and row.source_bone in rename_map:
            row.source_bone = rename_map[row.source_bone]

    # Add missing non-weighted reference bones
    lookup = _build_bone_lookup(props, arm)
    created = add_missing_reference_bones(
        arm,
        lookup,
        add_root_motion=props.add_root_motion,
        add_wpn_bones=props.add_wpn_bones,
        add_jiggle_primary=props.add_jiggle_primary,
        add_head_twist=props.add_head_twist,
        add_scapulae=props.add_scapulae,
        facing=props.facing_direction,
        final_name_fn=final_fn,
    )
    if created:
        for row in props.mappings:
            if not row.source_bone and row.ct_name in lookup:
                row.source_bone = lookup[row.ct_name]
        messages.append(f"Added reference bone(s): {', '.join(created)}")

    _refresh_cached_stats(props)
    return True, messages


def _execute_orient(props) -> Tuple[bool, List[str]]:
    arm = props.target_armature
    if not arm or arm.type != "ARMATURE":
        return False, ["Select a valid Target Armature first."]

    _ensure_mapping_rows(props)
    lookup = _build_bone_lookup(props, arm)
    if not lookup:
        return False, ["No mapped or CS2-named bones found on target armature."]

    count, warn_list = orient_bones_to_cs2(
        arm,
        lookup,
        facing=props.facing_direction,
        pose_aware=props.pose_aware_orient,
    )
    msgs = list(warn_list)
    msgs.append(f"Oriented and rolled {count} bone(s) to CS2 standard.")
    return True, msgs


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class ML2CS2MPTS_OT_auto_match(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.auto_match"
    bl_label = "Auto-Match Bones"
    bl_description = "Automatically match armature bones to CS2 CT bone names"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        if not props.target_armature:
            props.target_armature = _find_default_target_armature(context)
        if not props.target_armature:
            self.report({"ERROR"}, "No Armature found in scene.")
            return {"CANCELLED"}

        _ensure_mapping_rows(props)
        guessed = auto_match_bones(props.target_armature)
        matched = 0
        for row in props.mappings:
            if row.ct_name in guessed:
                row.source_bone = guessed[row.ct_name]
                matched += 1
            else:
                row.source_bone = ""

        if not props.export_path:
            ext = ".dmx" if props.export_format == "DMX" else ".fbx"
            props.export_path = get_default_export_path(props.target_armature, ext=ext)

        _refresh_cached_stats(props)
        props.last_status = format_text("Auto-matched {count} bone(s).", count=matched)
        self.report({"INFO"}, props.last_status)
        return {"FINISHED"}


class ML2CS2MPTS_OT_pick_active_bone(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.pick_active_bone"
    bl_label = "Pick Active Bone"
    bl_description = "Assign the currently active/selected bone in the 3D Viewport to this CS2 bone row"
    bl_options = {"REGISTER", "UNDO"}

    row_index: IntProperty()

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        arm = props.target_armature
        if not arm or self.row_index < 0 or self.row_index >= len(props.mappings):
            return {"CANCELLED"}

        bone_name = ""
        if context.active_pose_bone and context.active_object == arm:
            bone_name = context.active_pose_bone.name
        elif context.active_bone and context.active_object == arm:
            bone_name = context.active_bone.name
        elif arm.data.bones.active:
            bone_name = arm.data.bones.active.name

        if not bone_name:
            self.report({"WARNING"}, "Select a bone on the Target Armature in Pose or Edit Mode first.")
            return {"CANCELLED"}

        props.mappings[self.row_index].source_bone = bone_name
        props.active_mapping_index = self.row_index
        _refresh_cached_stats(props)
        return {"FINISHED"}


class ML2CS2MPTS_OT_clear_row(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.clear_row"
    bl_label = "Clear Row"
    bl_description = "Clear the assigned model bone on this row"
    bl_options = {"REGISTER", "UNDO"}

    row_index: IntProperty()

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        if 0 <= self.row_index < len(props.mappings):
            props.mappings[self.row_index].source_bone = ""
            _refresh_cached_stats(props)
        return {"FINISHED"}


class ML2CS2MPTS_OT_refresh_stats(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.refresh_stats"
    bl_label = "Check Polycount & Extra Bones"
    bl_description = "Recalculate triangle count and scan for non-ASCII bone names"

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        _ensure_mapping_rows(props)
        _refresh_cached_stats(props)
        if is_polycount_high(props.cached_triangles):
            self.report(
                {"WARNING"},
                format_text(
                    "High polycount: {count:,} tris (> {threshold:,}). Consider using Decimate before export.",
                    count=props.cached_triangles,
                    threshold=POLYCOUNT_WARN_TRIANGLES,
                ),
            )
        else:
            self.report(
                {"INFO"},
                format_text("Polycount: {count:,} tris.", count=props.cached_triangles),
            )
        return {"FINISHED"}


class ML2CS2MPTS_OT_rotate_to_front(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.rotate_to_front"
    bl_label = "Rotate Character to -Y Front"
    bl_description = "Rotate the character object around World Z so it faces Blender -Y"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        if not props.target_armature:
            self.report({"ERROR"}, "No Target Armature selected.")
            return {"CANCELLED"}
        msg = rotate_armature_to_front(props.target_armature, props.facing_direction)
        props.facing_direction = "-Y"
        props.last_status = msg
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class ML2CS2MPTS_OT_match_height(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.match_height"
    bl_label = "Match CT Height"
    bl_description = "Uniformly scale the character to match SAS Golden Standard height"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        _ensure_height_mesh_rows(props)
        included_mesh_names = {
            item.mesh_name for item in props.height_meshes if item.include
        }
        ok, msg = match_ct_height(props.target_armature, included_mesh_names)
        props.last_status = msg
        self.report({"INFO" if ok else "ERROR"}, msg)
        return {"FINISHED"} if ok else {"CANCELLED"}


class ML2CS2MPTS_OT_refresh_height_meshes(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.refresh_height_meshes"
    bl_label = "Refresh Height Mesh List"
    bl_description = "Refresh linked meshes available for the CT height reference"

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        _ensure_height_mesh_rows(props)
        self.report(
            {"INFO"},
            format_text("Found {count} linked mesh object(s).", count=len(props.height_meshes)),
        )
        return {"FINISHED"}


class ML2CS2MPTS_OT_auto_pose_ct(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.auto_pose_ct"
    bl_label = "Auto-Pose Limbs to CT A-Pose"
    bl_description = "Rotate mapped limb bones into the CT Golden Standard A-pose (and optionally apply as Rest Pose)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        arm = props.target_armature
        _ensure_mapping_rows(props)
        lookup = _build_bone_lookup(props, arm)
        ok, msg = auto_pose_to_ct_apose(
            arm,
            lookup,
            facing=props.facing_direction,
            apply_rest_pose=props.auto_pose_apply_rest,
        )
        props.last_status = msg
        self.report({"INFO" if ok else "WARNING"}, msg)
        return {"FINISHED"} if ok else {"CANCELLED"}


class ML2CS2MPTS_OT_rename_and_add_bones(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.rename_and_add_bones"
    bl_label = "1. Rename & Add Missing Ref Bones"
    bl_description = "Rename mapped bones (preserving hierarchy & weights), optionally sanitize non-ASCII bones, and add missing reference bones"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        ok, msgs = _execute_rename_and_refs(props)
        summary = " | ".join(msgs)
        props.last_status = summary
        self.report({"INFO" if ok else "ERROR"}, summary)
        return {"FINISHED"} if ok else {"CANCELLED"}


class ML2CS2MPTS_OT_orient_bones(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.orient_bones"
    bl_label = "2. Orient & Roll Bones to CS2"
    bl_description = "Rotate and roll CS2 bones to match CS2 CT orientation rules"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        ok, msgs = _execute_orient(props)
        summary = " | ".join(msgs)
        props.last_status = summary
        self.report({"INFO" if ok else "ERROR"}, summary)
        return {"FINISHED"} if ok else {"CANCELLED"}


class ML2CS2MPTS_OT_run_all_rig(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.run_all_rig"
    bl_label = "Apply All Rig Steps (Rename + Refs + Orient)"
    bl_description = "Rename mapped bones, add missing reference bones, and orient/roll all bones to CS2"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        ok1, m1 = _execute_rename_and_refs(props)
        if not ok1:
            self.report({"ERROR"}, " | ".join(m1))
            return {"CANCELLED"}
        ok2, m2 = _execute_orient(props)
        summary = " | ".join(m1 + m2)
        props.last_status = summary
        self.report({"INFO" if ok2 else "ERROR"}, summary)
        return {"FINISHED"} if ok2 else {"CANCELLED"}


class ML2CS2MPTS_OT_export(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.export"
    bl_label = "Export for CS2"
    bl_description = "Export target character using CS2Ports FBX settings or Binary 9 / ModelDoc 22 DMX"

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        arm = props.target_armature
        if not arm or arm.type != "ARMATURE":
            self.report({"ERROR"}, "No valid Target Armature selected.")
            return {"CANCELLED"}

        if props.export_format == "DMX":
            if not is_dmx_exporter_available():
                self.report(
                    {"ERROR"},
                    "DMX export requires Blender Source Tools (io_scene_valvesource) to be enabled.",
                )
                return {"CANCELLED"}
        elif not hasattr(bpy.ops.export_scene, "fbx"):
            self.report({"ERROR"}, "Blender FBX exporter (io_scene_fbx) is not enabled.")
            return {"CANCELLED"}

        prep_ok, prep_msg = prepare_meshes_for_cs2(arm)
        if not prep_ok:
            props.last_status = prep_msg
            self.report({"ERROR"}, prep_msg)
            return {"CANCELLED"}

        _refresh_cached_stats(props)
        if is_polycount_high(props.cached_triangles):
            self.report(
                {"WARNING"},
                format_text(
                    "High Polycount ({count:,} tris > {threshold:,}): Consider using the Decimate modifier before final CS2 compile for better performance.",
                    count=props.cached_triangles,
                    threshold=POLYCOUNT_WARN_TRIANGLES,
                ),
            )

        out_path = props.export_path.strip()
        if not out_path:
            ext = ".dmx" if props.export_format == "DMX" else ".fbx"
            out_path = get_default_export_path(arm, ext=ext)
            props.export_path = out_path

        if props.export_format == "DMX":
            ok, export_msg = export_dmx_cs2(arm, out_path)
        else:
            ok, export_msg = export_fbx_cs2(arm, out_path)

        # Re-fetch props after DMX export since io_scene_valvesource runs ed.undo()
        msg = f"{prep_msg} {export_msg}"
        context.scene.ml2cs2mpts.last_status = msg
        self.report({"INFO" if ok else "ERROR"}, msg)
        return {"FINISHED"} if ok else {"CANCELLED"}


class ML2CS2MPTS_OT_wizard_popup(bpy.types.Operator):
    bl_idname = "ml2cs2mpts.wizard_popup"
    bl_label = "Majestic λ to CS2 Model Porting Toolset"
    bl_description = "Open table-style popup to map bones, rename/orient for CS2, check polycount, and export"
    bl_options = {"REGISTER", "UNDO"}

    run_rig_on_ok: BoolProperty(
        name="Rename, Add Ref Bones & Orient on OK",
        default=True,
    )
    export_on_ok: BoolProperty(
        name="Export File on OK",
        default=False,
    )

    def invoke(self, context, event):
        props = context.scene.ml2cs2mpts
        if not props.target_armature:
            props.target_armature = _find_default_target_armature(context)
        _ensure_mapping_rows(props)
        if props.target_armature and not any(r.source_bone for r in props.mappings):
            guessed = auto_match_bones(props.target_armature)
            for row in props.mappings:
                row.source_bone = guessed.get(row.ct_name, "")
        if not props.export_path and props.target_armature:
            ext = ".dmx" if props.export_format == "DMX" else ".fbx"
            props.export_path = get_default_export_path(props.target_armature, ext=ext)
        _refresh_cached_stats(props)
        return context.window_manager.invoke_props_dialog(self, width=780)

    def draw(self, context):
        layout = self.layout
        props = context.scene.ml2cs2mpts
        arm = props.target_armature

        # Top controls
        top = layout.box()
        r1 = top.row(align=True)
        r1.prop(props, "target_armature")
        r1.prop(props, "facing_direction", text="Facing")
        r1.operator("ml2cs2mpts.auto_match", text="Auto-Match", icon="SHADERFX")

        r2 = top.row(align=True)
        r2.prop(props, "category_filter", text="Category")
        r2.prop(props, "search_filter", text="", icon="VIEWZOOM")

        # Mapping table
        layout.template_list(
            "ML2CS2MPTS_UL_mapping_list",
            "",
            props,
            "mappings",
            props,
            "active_mapping_index",
            rows=11,
        )

        # Warnings box (missing required bones, non-ASCII, polycount)
        warnings = analyze_missing_bones(
            [(r.ct_name, r.source_bone, r.user_optional) for r in props.mappings]
        )
        if warnings or props.cached_non_ascii_count > 0 or is_polycount_high(props.cached_triangles):
            wbox = layout.box()
            for w in warnings:
                _draw_wrapped_label(wbox, w, icon="ERROR", width_chars=95)
            if props.cached_non_ascii_count > 0:
                wbox.label(
                    text=format_text(
                        "Detected {count} unmapped non-ASCII bone(s) (will sanitize to ASCII if enabled).",
                        count=props.cached_non_ascii_count,
                    ),
                    icon="INFO",
                )
            if is_polycount_high(props.cached_triangles):
                wbox.label(
                    text=format_text(
                        "High Polycount: {count:,} tris (> {threshold:,}) — consider Decimate before export.",
                        count=props.cached_triangles,
                        threshold=POLYCOUNT_WARN_TRIANGLES,
                    ),
                    icon="ERROR",
                )

        # Two-column options below table
        cols = layout.split(factor=0.5)
        c1 = cols.box()
        c1.label(text="Naming & Reference Bones", icon="BONE_DATA")
        c1.prop(props, "use_c_suffix")
        if props.use_c_suffix:
            sub = c1.row(align=True)
            sub.prop(props, "c_spine_head", text="Spine/Head", toggle=True)
            sub.prop(props, "c_arms", text="Arms", toggle=True)
            sub.prop(props, "c_legs", text="Legs", toggle=True)
            c1.prop(props, "use_short_neck_head_c")
        c1.prop(props, "rename_non_ascii")
        row_ref = c1.row(align=True)
        row_ref.prop(props, "add_root_motion", text="root_motion")
        row_ref.prop(props, "add_wpn_bones", text="wpnPivot/wpn")
        row_ref2 = c1.row(align=True)
        row_ref2.prop(props, "add_jiggle_primary", text="jiggle_primary")
        row_ref2.prop(props, "add_head_twist", text="head_TWIST")
        c1.prop(props, "add_scapulae", text="scapula_L/R")

        c2 = cols.box()
        c2.label(text="Orientation & Export", icon="EXPORT")
        c2.prop(props, "pose_aware_orient")
        c2.label(
            text=format_text("Triangle Count: {count:,}", count=props.cached_triangles),
            icon="MESH_DATA",
        )
        c2.prop(props, "export_format", text="Format")
        if props.export_format == "DMX" and not is_dmx_exporter_available():
            c2.label(text="Enable 'Blender Source Tools' for DMX!", icon="ERROR")
        c2.prop(props, "export_path", text="Path")

        act = layout.row(align=True)
        act.prop(self, "run_rig_on_ok", toggle=True)
        act.prop(self, "export_on_ok", toggle=True)

    def execute(self, context):
        props = context.scene.ml2cs2mpts
        all_msgs: List[str] = []

        if self.run_rig_on_ok:
            ok1, m1 = _execute_rename_and_refs(props)
            all_msgs.extend(m1)
            if not ok1:
                self.report({"ERROR"}, " | ".join(all_msgs))
                return {"CANCELLED"}
            ok2, m2 = _execute_orient(props)
            all_msgs.extend(m2)
            if not ok2:
                self.report({"ERROR"}, " | ".join(all_msgs))
                return {"CANCELLED"}

        if self.export_on_ok:
            res = bpy.ops.ml2cs2mpts.export()
            if "FINISHED" not in res:
                return {"CANCELLED"}
            props = context.scene.ml2cs2mpts
            all_msgs.append(props.last_status)

        if all_msgs:
            props = context.scene.ml2cs2mpts
            props.last_status = " | ".join(all_msgs)
            self.report({"INFO"}, props.last_status)
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Sidebar N-Panel
# ---------------------------------------------------------------------------

class ML2CS2MPTS_PT_main_panel(bpy.types.Panel):
    bl_label = "Majestic λ to CS2 Model Porting Toolset"
    bl_idname = "ML2CS2MPTS_PT_main_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "λ to CS2"

    def draw(self, context):
        layout = self.layout
        props = context.scene.ml2cs2mpts

        # Quick launch wizard button
        layout.operator("ml2cs2mpts.wizard_popup", text="Open Mapping Table Popup", icon="WINDOW")

        # Target setup box
        box = layout.box()
        box.prop(props, "target_armature")
        row = box.row(align=True)
        row.prop(props, "facing_direction", text="Facing")
        if props.facing_direction != "-Y":
            row.operator("ml2cs2mpts.rotate_to_front", text="To -Y", icon="ORIENTATION_GLOBAL")
        box.operator("ml2cs2mpts.auto_match", text="Auto-Match / Initialize Table", icon="SHADERFX")

        # Bone Mapping Table (note: Panel.draw is read-only, so init happens via Auto-Match/Popup/load_post)
        mbox = layout.box()
        mbox.label(text="1. Bone Mapping (CT -> Model)", icon="ARMATURE_DATA")
        if len(props.mappings) == 0:
            mbox.label(text="Click 'Auto-Match / Initialize Table' or open Popup to load CT bones.", icon="INFO")
        else:
            frow = mbox.row(align=True)
            frow.prop(props, "category_filter", text="")
            frow.prop(props, "search_filter", text="", icon="VIEWZOOM")

            mbox.template_list(
                "ML2CS2MPTS_UL_mapping_list",
                "",
                props,
                "mappings",
                props,
                "active_mapping_index",
                rows=10,
            )

            # Warnings
            warnings = analyze_missing_bones(
                [(r.ct_name, r.source_bone, r.user_optional) for r in props.mappings]
            )
            for w in warnings:
                wbox = mbox.box()
                wbox.alert = True
                _draw_wrapped_label(wbox, w, icon="ERROR", width_chars=44)

        # Naming & Ref Bones
        nbox = layout.box()
        nbox.label(text="2. Naming & Reference Bones", icon="BONE_DATA")
        nbox.prop(props, "use_c_suffix")
        if props.use_c_suffix:
            sub = nbox.row(align=True)
            sub.prop(props, "c_spine_head", text="Spine/Head", toggle=True)
            sub.prop(props, "c_arms", text="Arms", toggle=True)
            sub.prop(props, "c_legs", text="Legs", toggle=True)
            nbox.prop(props, "use_short_neck_head_c")

        nbox.prop(props, "rename_non_ascii")
        if props.cached_non_ascii_count > 0:
            nbox.label(
                text=format_text(
                    "Non-ASCII extra bones found: {count}",
                    count=props.cached_non_ascii_count,
                ),
                icon="INFO",
            )

        col_ref = nbox.column(align=True)
        r1 = col_ref.row(align=True)
        r1.prop(props, "add_root_motion", text="root_motion")
        r1.prop(props, "add_wpn_bones", text="wpnPivot/wpn")
        r2 = col_ref.row(align=True)
        r2.prop(props, "add_jiggle_primary", text="jiggle_primary")
        r2.prop(props, "add_head_twist", text="head_TWIST")
        col_ref.prop(props, "add_scapulae", text="scapula_L / scapula_R")

        nbox.operator("ml2cs2mpts.rename_and_add_bones", icon="SORTALPHA")

        # Pose & Orientation
        obox = layout.box()
        obox.label(text="3. Pose & Bone Orientation", icon="ORIENTATION_LOCAL")
        obox.prop(props, "pose_aware_orient")
        obox.operator("ml2cs2mpts.orient_bones", icon="CON_ROTLIKE")

        util = obox.box()
        util.label(text="Optional Pose / Height Helpers", icon="TOOL_SETTINGS")
        util.prop(props, "auto_pose_apply_rest")
        urow = util.row(align=True)
        urow.operator("ml2cs2mpts.auto_pose_ct", text="Auto-Pose to A-Pose", icon="POSE_HLT")
        urow.operator("ml2cs2mpts.match_height", text="Match CT Height", icon="EMPTY_SINGLE_ARROW")
        height_box = util.box()
        height_header = height_box.row(align=True)
        height_header.label(text="Meshes used for height bounds")
        height_header.operator("ml2cs2mpts.refresh_height_meshes", text="", icon="FILE_REFRESH")
        for item in props.height_meshes:
            height_box.prop(item, "include", text=item.mesh_name)
        if not props.height_meshes:
            height_box.label(text="Choose an armature and refresh the linked mesh list.", icon="INFO")

        layout.operator("ml2cs2mpts.run_all_rig", text="Run All Rig Steps", icon="PLAY")

        # Polycount & Export
        ebox = layout.box()
        erow = ebox.row(align=True)
        erow.label(text="4. Polycount & Export", icon="EXPORT")
        erow.operator("ml2cs2mpts.refresh_stats", text="", icon="FILE_REFRESH")

        prow = ebox.row()
        if is_polycount_high(props.cached_triangles):
            prow.alert = True
            prow.label(
                text=format_text(
                    "High Poly: {count:,} tris (> {threshold:,}) — Use Decimate!",
                    count=props.cached_triangles,
                    threshold=POLYCOUNT_WARN_TRIANGLES,
                ),
                icon="ERROR",
            )
        else:
            prow.label(
                text=format_text("Triangles: {count:,}", count=props.cached_triangles),
                icon="MESH_DATA",
            )

        ebox.prop(props, "export_format")
        if props.export_format == "DMX" and not is_dmx_exporter_available():
            drow = ebox.row()
            drow.alert = True
            drow.label(text="Enable 'Blender Source Tools' for .dmx export", icon="ERROR")

        ebox.prop(props, "export_path", text="File")
        exp_row = ebox.row()
        exp_row.enabled = not (props.export_format == "DMX" and not is_dmx_exporter_available())
        exp_row.operator("ml2cs2mpts.export", icon="EXPORT")
        ebox.label(
            text="Every export limits weights to 4 and bakes/removes shape keys.",
            icon="INFO",
        )

        recommendations = layout.box()
        recommendations.label(
            text="Community Recommendations (Third-Party, Not Sponsored)",
            icon="INFO",
        )
        op = recommendations.operator(
            "wm.url_open",
            text="Bone / Vertex Group Merge",
            icon="URL",
        )
        op.url = "https://extensions.blender.org/add-ons/org-tayou-bone-vertex-group-merge/"
        op = recommendations.operator(
            "wm.url_open",
            text="Pose to Rest Pose",
            icon="URL",
        )
        op.url = "https://github.com/kxn4t/pose-to-rest-pose"
        op = recommendations.operator(
            "wm.url_open",
            text="Blender Source Tools (DMX Export)",
            icon="URL",
        )
        op.url = "https://steamcommunity.com/groups/BlenderSourceTools/discussions/0/"
        op = recommendations.operator(
            "wm.url_open",
            text="SourceIO (Source Engine Asset Importer)",
            icon="URL",
        )
        op.url = "https://github.com/REDxEYE/SourceIO"

        acknowledgements = layout.box()
        acknowledgements.label(text="Acknowledgements", icon="HEART")
        acknowledgements.label(text="Oylsister — EnemyDowns")
        acknowledgements.label(text="Andrei & Otakku — cOLa TeaM")
        acknowledgements.label(text="Source2 ZE — especially gxp")
        acknowledgements.label(text="Toppi / PulseModel — ag2proportion.exe")

        if props.last_status:
            sbox = layout.box()
            _draw_wrapped_label(sbox, props.last_status, icon="INFO", width_chars=44)


# ---------------------------------------------------------------------------
# Menus & Registration
# ---------------------------------------------------------------------------

def _draw_menu_entry(self, context):
    self.layout.operator(ML2CS2MPTS_OT_wizard_popup.bl_idname, text="Majestic λ to CS2 Model Porting Toolset", icon="ARMATURE_DATA")


@bpy.app.handlers.persistent
def _on_load_post(_dummy):
    scene = getattr(bpy.context, "scene", None)
    if scene and hasattr(scene, "ml2cs2mpts"):
        _ensure_mapping_rows(scene.ml2cs2mpts)
        _ensure_height_mesh_rows(scene.ml2cs2mpts)


CLASSES = (
    ML2CS2MPTSMappingItem,
    ML2CS2MPTSHeightMeshItem,
    ML2CS2MPTSProperties,
    ML2CS2MPTS_UL_mapping_list,
    ML2CS2MPTS_OT_auto_match,
    ML2CS2MPTS_OT_pick_active_bone,
    ML2CS2MPTS_OT_clear_row,
    ML2CS2MPTS_OT_refresh_stats,
    ML2CS2MPTS_OT_rotate_to_front,
    ML2CS2MPTS_OT_match_height,
    ML2CS2MPTS_OT_refresh_height_meshes,
    ML2CS2MPTS_OT_auto_pose_ct,
    ML2CS2MPTS_OT_rename_and_add_bones,
    ML2CS2MPTS_OT_orient_bones,
    ML2CS2MPTS_OT_run_all_rig,
    ML2CS2MPTS_OT_export,
    ML2CS2MPTS_OT_wizard_popup,
    ML2CS2MPTS_PT_main_panel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ml2cs2mpts = PointerProperty(type=ML2CS2MPTSProperties)
    bpy.types.VIEW3D_MT_object.append(_draw_menu_entry)
    bpy.types.VIEW3D_MT_pose.append(_draw_menu_entry)
    bpy.types.TOPBAR_MT_file_export.append(_draw_menu_entry)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)


def unregister():
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    bpy.types.TOPBAR_MT_file_export.remove(_draw_menu_entry)
    bpy.types.VIEW3D_MT_pose.remove(_draw_menu_entry)
    bpy.types.VIEW3D_MT_object.remove(_draw_menu_entry)
    if hasattr(bpy.types.Scene, "ml2cs2mpts"):
        del bpy.types.Scene.ml2cs2mpts
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
