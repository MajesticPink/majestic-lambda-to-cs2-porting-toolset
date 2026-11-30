"""Rigging operations: bone/weight renaming, reference bone insertion, auto-posing, height scaling, and CS2 bone orientation."""

import math
from typing import Dict, List, Optional, Set, Tuple
import bpy
from mathutils import Matrix, Quaternion, Vector

from .reference_data import (
    CT_BONE_SPECS,
    CT_SPEC_BY_NAME,
    GOLDEN_BONES,
    SAS_HEAD_Z_BU,
    SAS_MESH_HEIGHT_BU,
    SAS_SCALE_LENGTH,
)


FACING_DIRECTIONS = [
    ("-Y", "-Y (Blender Front)", "Character faces -Y (standard Blender front & CS2Ports default)"),
    ("+Y", "+Y (Back)", "Character faces +Y"),
    ("+X", "+X (Right)", "Character faces +X"),
    ("-X", "-X (Left)", "Character faces -X"),
]


def get_facing_rotation(facing: str) -> Matrix:
    """Return 3x3 world rotation matrix rotating standard -Y facing to target facing."""
    angles = {
        "-Y": 0.0,
        "+Y": math.pi,
        "+X": math.pi * 0.5,
        "-X": -math.pi * 0.5,
    }
    return Matrix.Rotation(angles.get(facing, 0.0), 3, "Z")


def get_armature_meshes(armature_obj) -> List[bpy.types.Object]:
    """Return all scene MESH objects deformed by or parented to armature_obj."""
    if not armature_obj:
        return []
    meshes: List[bpy.types.Object] = []
    seen = set()
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or obj.name in seen:
            continue
        is_linked = obj.parent == armature_obj
        if not is_linked:
            for mod in obj.modifiers:
                if mod.type == "ARMATURE" and mod.object == armature_obj:
                    is_linked = True
                    break
        if is_linked:
            seen.add(obj.name)
            meshes.append(obj)
    return meshes


def _swing_quat(v_from: Vector, v_to: Vector) -> Quaternion:
    """Return shortest-arc Quaternion rotating unit vector v_from to v_to."""
    a = v_from.normalized()
    b = v_to.normalized()
    if a.length < 1e-6 or b.length < 1e-6:
        return Quaternion()
    return a.rotation_difference(b)


def _ortho_frame(x_vec: Vector, ref_z: Vector) -> Tuple[Vector, Vector, Vector]:
    """Build orthonormal right-handed (X, Y, Z) frame given X and a Z hint."""
    x = x_vec.normalized()
    z_proj = ref_z - ref_z.dot(x) * x
    if z_proj.length < 1e-5:
        fallback = Vector((1.0, 0.0, 0.0)) if abs(x.x) < 0.9 else Vector((0.0, 1.0, 0.0))
        z_proj = fallback - fallback.dot(x) * x
    z = z_proj.normalized()
    y = z.cross(x).normalized()
    z = x.cross(y).normalized()
    return x, y, z


def _frame_rot_diff(
    src_frame: Tuple[Vector, Vector, Vector],
    dst_frame: Tuple[Vector, Vector, Vector],
) -> Quaternion:
    """Return world rotation taking orthonormal src_frame to dst_frame."""
    m_src = Matrix((src_frame[0], src_frame[1], src_frame[2])).transposed()
    m_dst = Matrix((dst_frame[0], dst_frame[1], dst_frame[2])).transposed()
    return (m_dst @ m_src.inverted()).to_quaternion()


def _g_frame(ct_name: str, rot_face: Matrix) -> Tuple[Vector, Vector, Vector]:
    """Return Golden Standard (X, Y, Z) vectors rotated by facing direction."""
    g = GOLDEN_BONES[ct_name]
    return (
        (rot_face @ Vector(g["x"])).normalized(),
        (rot_face @ Vector(g["y"])).normalized(),
        (rot_face @ Vector(g["z"])).normalized(),
    )


def _g_dir(parent_ct: str, child_ct: str, rot_face: Matrix) -> Vector:
    """Return normalized world direction between two Golden Standard bone heads."""
    hp = Vector(GOLDEN_BONES[parent_ct]["head"])
    hc = Vector(GOLDEN_BONES[child_ct]["head"])
    return (rot_face @ (hc - hp)).normalized()


def _rot_frame(frame: Tuple[Vector, Vector, Vector], q: Quaternion) -> Tuple[Vector, Vector, Vector]:
    return (
        (q @ frame[0]).normalized(),
        (q @ frame[1]).normalized(),
        (q @ frame[2]).normalized(),
    )


def rotate_armature_to_front(armature_obj, current_facing: str) -> str:
    """Rotate armature object around World Z so character faces Blender -Y."""
    if not armature_obj or current_facing == "-Y":
        return "Already facing -Y."
    # Inverse of get_facing_rotation brings current_facing -> -Y
    inv_rot = get_facing_rotation(current_facing).inverted()
    prev_mode = armature_obj.mode
    if prev_mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    # Also rotate any unparented deformed meshes so mesh + armature stay aligned
    targets = [armature_obj]
    for m in get_armature_meshes(armature_obj):
        if m.parent != armature_obj:
            targets.append(m)

    for obj in targets:
        mw = obj.matrix_world.copy()
        loc = mw.to_translation()
        rot3 = inv_rot @ mw.to_3x3()
        new_mw = rot3.to_4x4()
        new_mw.translation = inv_rot @ loc
        obj.matrix_world = new_mw

    bpy.context.view_layer.update()
    return f"Rotated character from {current_facing} to -Y front."


def match_ct_height(
    armature_obj,
    included_mesh_names: Optional[Set[str]] = None,
) -> Tuple[bool, str]:
    """Uniformly scale the target using included mesh bounds to match SAS CT height."""
    if not armature_obj or armature_obj.type != "ARMATURE":
        return False, "No valid target armature selected."

    prev_mode = armature_obj.mode
    if prev_mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    linked_meshes = get_armature_meshes(armature_obj)
    meshes = linked_meshes
    if included_mesh_names is not None:
        meshes = [mesh for mesh in meshes if mesh.name in included_mesh_names]
        if not meshes:
            return False, "Check at least one linked mesh to use as the height reference."
    scene_scale = max(bpy.context.scene.unit_settings.scale_length, 1e-4)
    unit_ratio = SAS_SCALE_LENGTH / scene_scale

    # Check if an in-scene CT reference mesh exists for exact comparison, else use SAS constants
    target_height = SAS_MESH_HEIGHT_BU * unit_ratio
    current_height = 0.0
    min_z = 0.0

    if meshes:
        zs = [
            (m.matrix_world @ v.co).z
            for m in meshes
            for v in m.data.vertices
        ]
        if zs:
            min_z = min(zs)
            current_height = max(zs) - min_z
    else:
        zs = [
            (armature_obj.matrix_world @ b.head_local).z
            for b in armature_obj.data.bones
        ]
        if zs:
            min_z = min(zs)
            current_height = max(zs) - min_z
            target_height = SAS_HEAD_Z_BU * unit_ratio

    if current_height < 1e-5:
        return False, "Cannot determine current character height (zero bounds)."

    factor = target_height / current_height
    targets = [armature_obj] + [m for m in linked_meshes if m.parent != armature_obj]
    for obj in targets:
        obj.scale = obj.scale * factor
        obj.location.z = (obj.location.z - min_z) * factor

    bpy.context.view_layer.update()
    return True, f"Scaled character by {factor:.4f}x to match CT height."


def rename_bones_and_weights(
    armature_obj,
    rename_map: Dict[str, str],
) -> Tuple[int, List[str]]:
    """Two-pass collision-safe rename of bones and synced vertex groups.

    Args:
        armature_obj: Target Armature object.
        rename_map: {old_bone_name: new_bone_name}.
    Returns:
        (renamed_count, warnings)
    """
    warnings: List[str] = []
    if not armature_obj or armature_obj.type != "ARMATURE":
        return 0, ["Invalid armature."]

    arm = armature_obj.data
    effective: Dict[str, str] = {}
    seen_targets: Dict[str, str] = {}

    for old_name, new_name in rename_map.items():
        if not old_name or not new_name or old_name == new_name:
            continue
        if old_name not in arm.bones:
            warnings.append(f"Source bone '{old_name}' not found on armature.")
            continue
        if new_name in seen_targets:
            warnings.append(
                f"Duplicate target name '{new_name}' (skipping '{old_name}', already assigned from '{seen_targets[new_name]}')."
            )
            continue
        seen_targets[new_name] = old_name
        effective[old_name] = new_name

    if not effective:
        return 0, warnings

    # Check collisions with unmapped existing bones
    existing_names = {b.name for b in arm.bones}
    colliding = [
        new_n for new_n in effective.values()
        if new_n in existing_names and new_n not in effective
    ]
    if colliding:
        # Rename colliding unmapped bones out of the way cleanly with _orig suffix
        for cname in colliding:
            fallback = f"{cname}_orig"
            idx = 1
            while fallback in existing_names or fallback in effective.values():
                fallback = f"{cname}_orig_{idx}"
                idx += 1
            warnings.append(f"Existing unmapped bone '{cname}' renamed to '{fallback}' to avoid collision.")
            effective[cname] = fallback
            existing_names.add(fallback)

    prev_active = bpy.context.view_layer.objects.active
    prev_mode = armature_obj.mode
    bpy.context.view_layer.objects.active = armature_obj
    if prev_mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    meshes = get_armature_meshes(armature_obj)

    # Pass 1: Move to unique temporary names
    temp_map: Dict[str, Tuple[str, str]] = {}
    for idx, (old_name, new_name) in enumerate(effective.items()):
        tmp_name = f"__cs2tmp_{idx}_{abs(hash(old_name)) % 99999}__"
        while tmp_name in arm.bones:
            tmp_name += "_"
        arm.bones[old_name].name = tmp_name
        temp_map[tmp_name] = (old_name, new_name)

        # Ensure vertex groups follow if Blender didn't auto-rename (e.g. unparented mesh)
        for m in meshes:
            if old_name in m.vertex_groups and tmp_name not in m.vertex_groups:
                m.vertex_groups[old_name].name = tmp_name

    # Pass 2: Move from temporary names to final CS2 names
    for tmp_name, (_, new_name) in temp_map.items():
        if tmp_name in arm.bones:
            arm.bones[tmp_name].name = new_name
        for m in meshes:
            if tmp_name in m.vertex_groups and new_name not in m.vertex_groups:
                m.vertex_groups[tmp_name].name = new_name

    bpy.context.view_layer.update()
    if prev_active:
        bpy.context.view_layer.objects.active = prev_active
    return len(temp_map), warnings


def _compute_torso_scale(edit_bones, bone_lookup: Dict[str, str]) -> float:
    """Estimate world-to-SAS torso scale factor from target armature."""
    g_pelvis = Vector(GOLDEN_BONES["pelvis"]["head"])
    g_spine3 = Vector(GOLDEN_BONES["spine_3"]["head"])
    g_len = (g_spine3 - g_pelvis).length

    pelvis_name = bone_lookup.get("pelvis")
    spine3_name = bone_lookup.get("spine_3")
    if pelvis_name in edit_bones and spine3_name in edit_bones:
        t_len = (edit_bones[spine3_name].head - edit_bones[pelvis_name].head).length
        if t_len > 1e-5:
            return t_len / g_len
    return 1.0


def add_missing_reference_bones(
    armature_obj,
    bone_lookup: Dict[str, str],
    add_root_motion: bool = True,
    add_wpn_bones: bool = True,
    add_jiggle_primary: bool = True,
    add_head_twist: bool = False,
    add_scapulae: bool = False,
    facing: str = "-Y",
    final_name_fn=None,
) -> List[str]:
    """Create missing non-weighted CS2 reference bones in Edit Mode.

    Returns list of created bone names.
    """
    if not armature_obj or armature_obj.type != "ARMATURE":
        return []

    def resolve_name(ct_name: str) -> str:
        return final_name_fn(ct_name) if final_name_fn else ct_name

    rot_face = get_facing_rotation(facing)
    bpy.context.view_layer.objects.active = armature_obj
    bpy.ops.object.mode_set(mode="EDIT")

    ebones = armature_obj.data.edit_bones
    mw4 = armature_obj.matrix_world
    inv_mw4 = mw4.inverted()
    inv_rot3 = mw4.to_3x3().normalized().inverted()

    # Measure local-to-world scale ratio (handles armature object scale like 0.01 or 0.44)
    obj_scale = mw4.to_scale()
    avg_obj_scale = max((abs(obj_scale.x) + abs(obj_scale.y) + abs(obj_scale.z)) / 3.0, 1e-6)

    # Torso scale in world units relative to GOLDEN_BONES
    g_pelvis = Vector(GOLDEN_BONES["pelvis"]["head"])
    g_spine3 = Vector(GOLDEN_BONES["spine_3"]["head"])
    pelvis_b = ebones.get(bone_lookup.get("pelvis", ""))
    spine3_b = ebones.get(bone_lookup.get("spine_3", ""))

    # Fallback upper-torso anchor if spine_3 is missing
    upper_torso_ct = "spine_3"
    upper_torso_b = spine3_b
    if not upper_torso_b:
        for cand_ct in ("spine_2", "spine_1", "spine_0", "pelvis"):
            cand_b = ebones.get(bone_lookup.get(cand_ct, ""))
            if cand_b:
                upper_torso_ct = cand_ct
                upper_torso_b = cand_b
                break

    if pelvis_b and upper_torso_b and upper_torso_b != pelvis_b:
        g_anchor = Vector(GOLDEN_BONES[upper_torso_ct]["head"])
        w_torso = ((mw4 @ upper_torso_b.head) - (mw4 @ pelvis_b.head)).length
        w_scale = max(w_torso / max((g_anchor - g_pelvis).length, 1e-5), 1e-5)
    else:
        w_scale = 1.0

    created: List[str] = []

    def create_bone_world(
        ct_name: str,
        world_head: Vector,
        parent_ebone: Optional[bpy.types.EditBone],
        length_world: float,
    ) -> bpy.types.EditBone:
        actual_name = resolve_name(ct_name)
        eb = ebones.new(actual_name)
        gx, gy, gz = _g_frame(ct_name, rot_face)
        local_y = (inv_rot3 @ gy).normalized()
        local_z = (inv_rot3 @ gz).normalized()
        local_len = max(length_world / avg_obj_scale, 0.01)
        eb.head = inv_mw4 @ world_head
        eb.tail = eb.head + local_y * local_len
        eb.align_roll(local_z)
        eb.use_connect = False
        if parent_ebone:
            eb.parent = parent_ebone
        bone_lookup[ct_name] = actual_name
        created.append(actual_name)
        return eb

    # 1. root_motion
    root_eb = ebones.get(bone_lookup.get("root_motion", ""))
    if add_root_motion and "root_motion" not in bone_lookup:
        if pelvis_b:
            pw = mw4 @ pelvis_b.head
            root_wh = Vector((pw.x, pw.y, 0.0))
        else:
            root_wh = mw4 @ Vector((0.0, 0.0, 0.0))
        g_len = (Vector(GOLDEN_BONES["root_motion"]["tail"]) - Vector(GOLDEN_BONES["root_motion"]["head"])).length
        root_eb = create_bone_world("root_motion", root_wh, None, g_len * w_scale)
        if pelvis_b and pelvis_b.parent is None:
            pelvis_b.parent = root_eb

    # 2. wpnPivot & wpn
    if add_wpn_bones:
        wpn_pivot_eb = ebones.get(bone_lookup.get("wpnPivot", ""))
        if "wpnPivot" not in bone_lookup:
            if upper_torso_b:
                offset_g = g_spine3 - Vector(GOLDEN_BONES[upper_torso_ct]["head"])
                pivot_wh = (mw4 @ upper_torso_b.head) + (rot_face @ offset_g) * w_scale
            else:
                pivot_wh = rot_face @ (g_spine3 * w_scale)
            g_len = (Vector(GOLDEN_BONES["wpnPivot"]["tail"]) - Vector(GOLDEN_BONES["wpnPivot"]["head"])).length
            wpn_pivot_eb = create_bone_world("wpnPivot", pivot_wh, root_eb, g_len * w_scale)

        if "wpn" not in bone_lookup:
            wpn_wh = (mw4 @ root_eb.head) if root_eb else Vector((0.0, 0.0, 0.0))
            g_len = (Vector(GOLDEN_BONES["wpn"]["tail"]) - Vector(GOLDEN_BONES["wpn"]["head"])).length
            create_bone_world("wpn", wpn_wh, wpn_pivot_eb, g_len * w_scale)

    # 3. jiggle_primary
    if add_jiggle_primary and "jiggle_primary" not in bone_lookup and upper_torso_b:
        offset_g = Vector(GOLDEN_BONES["jiggle_primary"]["head"]) - Vector(GOLDEN_BONES[upper_torso_ct]["head"])
        jiggle_wh = (mw4 @ upper_torso_b.head) + (rot_face @ offset_g) * w_scale
        g_len = (Vector(GOLDEN_BONES["jiggle_primary"]["tail"]) - Vector(GOLDEN_BONES["jiggle_primary"]["head"])).length
        create_bone_world("jiggle_primary", jiggle_wh, upper_torso_b, g_len * w_scale)

    # 4. head_0_TWIST
    neck_b = ebones.get(bone_lookup.get("neck_0", ""))
    head_b = ebones.get(bone_lookup.get("head_0", ""))
    if add_head_twist and "head_0_TWIST" not in bone_lookup and neck_b:
        if head_b:
            tw_wh = ((mw4 @ neck_b.head) + (mw4 @ head_b.head)) * 0.5
        else:
            offset_g = Vector(GOLDEN_BONES["head_0_TWIST"]["head"]) - Vector(GOLDEN_BONES["neck_0"]["head"])
            tw_wh = (mw4 @ neck_b.head) + (rot_face @ offset_g) * w_scale
        g_len = (Vector(GOLDEN_BONES["head_0_TWIST"]["tail"]) - Vector(GOLDEN_BONES["head_0_TWIST"]["head"])).length
        create_bone_world("head_0_TWIST", tw_wh, neck_b, g_len * w_scale)

    # 5. scapula_L / scapula_R
    if add_scapulae:
        for side in ("L", "R"):
            scap_key = f"scapula_{side}"
            clav_key = f"clavicle_{side}"
            clav_b = ebones.get(bone_lookup.get(clav_key, ""))
            if scap_key not in bone_lookup and clav_b:
                offset_g = Vector(GOLDEN_BONES[scap_key]["head"]) - Vector(GOLDEN_BONES[clav_key]["head"])
                scap_wh = (mw4 @ clav_b.head) + (rot_face @ offset_g) * w_scale
                g_len = (Vector(GOLDEN_BONES[scap_key]["tail"]) - Vector(GOLDEN_BONES[scap_key]["head"])).length
                create_bone_world(scap_key, scap_wh, clav_b, g_len * w_scale)

    bpy.ops.object.mode_set(mode="OBJECT")
    return created


def orient_bones_to_cs2(
    armature_obj,
    bone_lookup: Dict[str, str],
    facing: str = "-Y",
    pose_aware: bool = True,
) -> Tuple[int, List[str]]:
    """Rotate and roll mapped CS2 bones to match CS2 CT orientation rules.

    Disconnects `use_connect` on target bones so joint head positions stay intact.
    """
    if not armature_obj or armature_obj.type != "ARMATURE":
        return 0, ["No valid armature."]

    warnings: List[str] = []
    rot_face = get_facing_rotation(facing)
    left_world = (rot_face @ Vector((1.0, 0.0, 0.0))).normalized()

    bpy.context.view_layer.objects.active = armature_obj
    bpy.ops.object.mode_set(mode="EDIT")

    ebones = armature_obj.data.edit_bones
    mw4 = armature_obj.matrix_world
    inv_rot3 = mw4.to_3x3().normalized().inverted()

    # Disconnect adjusted bones and connected children before changing any tails.
    adjusted_bones = {
        bname for bname in bone_lookup.values() if bname in ebones
    }
    disconnected_count = 0
    for eb in ebones:
        if eb.name in adjusted_bones or (
            eb.use_connect and eb.parent and eb.parent.name in adjusted_bones
        ):
            if eb.use_connect:
                disconnected_count += 1
            eb.use_connect = False
    if disconnected_count:
        warnings.append(
            f"Cleared Connected on {disconnected_count} adjusted/attached bone(s); parent hierarchy was kept."
        )

    def head_w(ct_name: str) -> Optional[Vector]:
        bname = bone_lookup.get(ct_name)
        if bname and bname in ebones:
            return mw4 @ ebones[bname].head
        return None

    def chain_dir_w(ct_name: str, child_ct: Optional[str], fallback_ct: Optional[str] = None) -> Optional[Vector]:
        h0 = head_w(ct_name)
        if h0 is None:
            return None
        for cand in (child_ct, fallback_ct):
            if cand:
                h1 = head_w(cand)
                if h1 is not None and (h1 - h0).length > 1e-6:
                    return (h1 - h0).normalized()
        return None

    computed_frames: Dict[str, Tuple[Vector, Vector, Vector]] = {}

    if not pose_aware:
        # Strict Golden Standard world orientation (rotated only by facing)
        for ct_name in bone_lookup:
            if ct_name in GOLDEN_BONES:
                computed_frames[ct_name] = _g_frame(ct_name, rot_face)
    else:
        # 1. Fixed root / weapon / pelvis / head frames
        for fixed_ct in ("root_motion", "wpnPivot", "wpn", "pelvis", "head_0"):
            if fixed_ct in bone_lookup and fixed_ct in GOLDEN_BONES:
                computed_frames[fixed_ct] = _g_frame(fixed_ct, rot_face)

        # 2. Spine & neck chain (X along bone chain, Z = character left, Y = forward)
        spine_chain = [
            ("spine_0", "spine_1"),
            ("spine_1", "spine_2"),
            ("spine_2", "spine_3"),
            ("spine_3", "neck_0"),
            ("neck_0", "head_0"),
        ]
        for ct_name, child_ct in spine_chain:
            if ct_name not in bone_lookup:
                continue
            d = chain_dir_w(ct_name, child_ct)
            if d is None:
                # Fallback: try any higher spine bone up to head_0
                idx = [c[0] for c in spine_chain].index(ct_name)
                for next_ct, _ in spine_chain[idx + 1:]:
                    d = chain_dir_w(ct_name, next_ct)
                    if d is not None:
                        break
                if d is None:
                    d = chain_dir_w(ct_name, "head_0")
            if d is not None:
                computed_frames[ct_name] = _ortho_frame(d, left_world)
            else:
                computed_frames[ct_name] = _g_frame(ct_name, rot_face)

        # head_0_TWIST follows neck_0
        if "head_0_TWIST" in bone_lookup:
            computed_frames["head_0_TWIST"] = computed_frames.get("neck_0", _g_frame("head_0_TWIST", rot_face))

        # jiggle_primary follows spine_3 rotation delta
        if "jiggle_primary" in bone_lookup:
            if "spine_3" in computed_frames:
                q_sp3 = _frame_rot_diff(_g_frame("spine_3", rot_face), computed_frames["spine_3"])
                computed_frames["jiggle_primary"] = _rot_frame(_g_frame("jiggle_primary", rot_face), q_sp3)
            else:
                computed_frames["jiggle_primary"] = _g_frame("jiggle_primary", rot_face)

        # 3. Arm chains & fingers (L & R)
        for side in ("L", "R"):
            clav_ct = f"clavicle_{side}"
            upper_ct = f"arm_upper_{side}"
            lower_ct = f"arm_lower_{side}"
            hand_ct = f"hand_{side}"
            scap_ct = f"scapula_{side}"

            # Clavicle
            q_clav = Quaternion()
            if clav_ct in bone_lookup:
                d = chain_dir_w(clav_ct, upper_ct)
                if d is not None:
                    q_clav = _swing_quat(_g_dir(clav_ct, upper_ct, rot_face), d)
                computed_frames[clav_ct] = _rot_frame(_g_frame(clav_ct, rot_face), q_clav)

            if scap_ct in bone_lookup:
                computed_frames[scap_ct] = _rot_frame(_g_frame(scap_ct, rot_face), q_clav)

            # Upper arm (independent swing from Golden arm_upper avoids clavicle tilt quirks)
            q_upper = Quaternion()
            if upper_ct in bone_lookup:
                d = chain_dir_w(upper_ct, lower_ct)
                if d is not None:
                    q_upper = _swing_quat(_g_dir(upper_ct, lower_ct, rot_face), d)
                computed_frames[upper_ct] = _rot_frame(_g_frame(upper_ct, rot_face), q_upper)

            # Forearm (propagate q_upper, then swing to actual elbow->wrist)
            q_lower = q_upper
            if lower_ct in bone_lookup:
                pred_dir = q_upper @ _g_dir(lower_ct, hand_ct, rot_face)
                d = chain_dir_w(lower_ct, hand_ct)
                if d is not None:
                    q_lower = _swing_quat(pred_dir, d) @ q_upper
                computed_frames[lower_ct] = _rot_frame(_g_frame(lower_ct, rot_face), q_lower)

            # Hand (knuckle-plane aware if index & pinky exist!)
            q_hand = q_lower
            if hand_ct in bone_lookup:
                base_hand = _rot_frame(_g_frame(hand_ct, rot_face), q_lower)
                h_head = head_w(hand_ct)

                # Determine hand forward vector toward middle finger (or finger centroid)
                h_fwd = chain_dir_w(hand_ct, f"finger_middle_meta_{side}", f"finger_middle_0_{side}")
                if h_fwd is None and h_head is not None:
                    finger_pts = [
                        head_w(f"finger_{fn}_0_{side}")
                        for fn in ("index", "middle", "ring", "pinky")
                    ]
                    finger_pts = [p for p in finger_pts if p is not None]
                    if finger_pts:
                        avg_pt = sum(finger_pts, Vector((0.0, 0.0, 0.0))) / len(finger_pts)
                        if (avg_pt - h_head).length > 1e-6:
                            h_fwd = (avg_pt - h_head).normalized()

                if h_fwd is not None:
                    target_x = h_fwd if side == "L" else -h_fwd
                    # Try knuckle vector (pinky - index on L; index - pinky on R)
                    idx_w = head_w(f"finger_index_0_{side}") or head_w(f"finger_index_meta_{side}")
                    pnk_w = head_w(f"finger_pinky_0_{side}") or head_w(f"finger_pinky_meta_{side}")
                    if idx_w is not None and pnk_w is not None and (pnk_w - idx_w).length > 1e-6:
                        knuckle = (pnk_w - idx_w) if side == "L" else (idx_w - pnk_w)
                        hand_frame = _ortho_frame(target_x, knuckle.normalized())
                    else:
                        q_h = _swing_quat(base_hand[0], target_x)
                        hand_frame = _rot_frame(base_hand, q_h)
                    q_hand = _frame_rot_diff(_g_frame(hand_ct, rot_face), hand_frame)
                else:
                    hand_frame = base_hand

                computed_frames[hand_ct] = hand_frame

            # Fingers (propagate q_hand and swing each segment along actual finger chain)
            finger_chains = [
                [f"finger_thumb_0_{side}", f"finger_thumb_1_{side}", f"finger_thumb_2_{side}"],
                [f"finger_index_meta_{side}", f"finger_index_0_{side}", f"finger_index_1_{side}", f"finger_index_2_{side}"],
                [f"finger_middle_meta_{side}", f"finger_middle_0_{side}", f"finger_middle_1_{side}", f"finger_middle_2_{side}"],
                [f"finger_ring_meta_{side}", f"finger_ring_0_{side}", f"finger_ring_1_{side}", f"finger_ring_2_{side}"],
                [f"finger_pinky_meta_{side}", f"finger_pinky_0_{side}", f"finger_pinky_1_{side}", f"finger_pinky_2_{side}"],
            ]
            for fchain in finger_chains:
                q_prev = q_hand
                present = [fn for fn in fchain if fn in bone_lookup]
                for i, fn in enumerate(present):
                    f_frame = _rot_frame(_g_frame(fn, rot_face), q_prev)
                    expected_dir = f_frame[0] if side == "L" else -f_frame[0]
                    if i + 1 < len(present):
                        actual_dir = chain_dir_w(fn, present[i + 1])
                        if actual_dir is not None:
                            q_step = _swing_quat(expected_dir, actual_dir)
                            f_frame = _rot_frame(f_frame, q_step)
                            q_prev = q_step @ q_prev
                    else:
                        # Distal leaf bone: follow existing tail direction only if it points roughly along the finger
                        eb = ebones.get(bone_lookup[fn])
                        if eb and (eb.tail - eb.head).length > 1e-6:
                            cur_tail_dir = (mw4.to_3x3().normalized() @ (eb.tail - eb.head)).normalized()
                            if cur_tail_dir.dot(expected_dir) > 0.35:
                                q_step = _swing_quat(expected_dir, cur_tail_dir)
                                f_frame = _rot_frame(f_frame, q_step)
                    computed_frames[fn] = f_frame

        # 4. Leg chains (L & R) with foot-yaw alignment
        for side in ("L", "R"):
            up_ct = f"leg_upper_{side}"
            low_ct = f"leg_lower_{side}"
            ank_ct = f"ankle_{side}"
            ball_ct = f"ball_{side}"

            # Estimate foot horizontal yaw from ankle -> ball
            q_yaw = Quaternion()
            ank_h = head_w(ank_ct)
            ball_h = head_w(ball_ct)
            if ank_h is not None and ball_h is not None:
                foot_horiz = Vector((ball_h.x - ank_h.x, ball_h.y - ank_h.y, 0.0))
                if foot_horiz.length > 1e-5:
                    g_ank_h = rot_face @ Vector(GOLDEN_BONES[ank_ct]["head"])
                    g_ball_h = rot_face @ Vector(GOLDEN_BONES[ball_ct]["head"])
                    g_horiz = Vector((g_ball_h.x - g_ank_h.x, g_ball_h.y - g_ank_h.y, 0.0))
                    if g_horiz.length > 1e-5:
                        q_yaw = _swing_quat(g_horiz, foot_horiz)

            q_hip = q_yaw
            if up_ct in bone_lookup:
                base_up = _rot_frame(_g_frame(up_ct, rot_face), q_yaw)
                d = chain_dir_w(up_ct, low_ct)
                if d is not None:
                    expected = base_up[0] if side == "L" else -base_up[0]
                    q_step = _swing_quat(expected, d)
                    base_up = _rot_frame(base_up, q_step)
                    q_hip = q_step @ q_yaw
                computed_frames[up_ct] = base_up

            q_knee = q_hip
            if low_ct in bone_lookup:
                base_low = _rot_frame(_g_frame(low_ct, rot_face), q_hip)
                d = chain_dir_w(low_ct, ank_ct)
                if d is not None:
                    expected = base_low[0] if side == "L" else -base_low[0]
                    q_step = _swing_quat(expected, d)
                    base_low = _rot_frame(base_low, q_step)
                    q_knee = q_step @ q_hip
                computed_frames[low_ct] = base_low

            q_ank = q_knee
            if ank_ct in bone_lookup:
                base_ank = _rot_frame(_g_frame(ank_ct, rot_face), q_knee)
                d = chain_dir_w(ank_ct, ball_ct)
                if d is not None:
                    expected = base_ank[0] if side == "L" else -base_ank[0]
                    q_step = _swing_quat(expected, d)
                    base_ank = _rot_frame(base_ank, q_step)
                    q_ank = q_step @ q_knee
                computed_frames[ank_ct] = base_ank

            if ball_ct in bone_lookup:
                # ball_L has X = horizontal foot forward, Y = +Z_world, Z = X x Y (mirrored for R)
                if ank_h is not None and ball_h is not None:
                    foot_horiz = Vector((ball_h.x - ank_h.x, ball_h.y - ank_h.y, 0.0))
                    if foot_horiz.length > 1e-5:
                        fh = foot_horiz.normalized()
                        if side == "L":
                            bx = fh
                            by = Vector((0.0, 0.0, 1.0))
                            bz = bx.cross(by).normalized()
                        else:
                            bx = -fh
                            by = Vector((0.0, 0.0, -1.0))
                            bz = bx.cross(by).normalized()
                        computed_frames[ball_ct] = (bx, by, bz)
                    else:
                        computed_frames[ball_ct] = _rot_frame(_g_frame(ball_ct, rot_face), q_yaw)
                else:
                    computed_frames[ball_ct] = _rot_frame(_g_frame(ball_ct, rot_face), q_yaw)

        # 5. Twist bones & remaining optional bones
        for ct_name in bone_lookup:
            if ct_name in computed_frames:
                continue
            spec = CT_SPEC_BY_NAME.get(ct_name)
            if spec and spec.twist_of and spec.twist_of in computed_frames:
                computed_frames[ct_name] = computed_frames[spec.twist_of]
            elif ct_name in GOLDEN_BONES:
                computed_frames[ct_name] = _g_frame(ct_name, rot_face)

    # Apply computed frames to EditBones
    oriented_count = 0
    for ct_name, frame in computed_frames.items():
        bname = bone_lookup.get(ct_name)
        if not bname or bname not in ebones:
            continue
        eb = ebones[bname]
        wx, wy, wz = frame
        local_y = (inv_rot3 @ wy).normalized()
        local_z = (inv_rot3 @ wz).normalized()
        bone_len = max(eb.length, 0.01)
        eb.tail = eb.head + local_y * bone_len
        eb.align_roll(local_z)
        oriented_count += 1

    bpy.ops.object.mode_set(mode="OBJECT")
    return oriented_count, warnings


def auto_pose_to_ct_apose(
    armature_obj,
    bone_lookup: Dict[str, str],
    facing: str = "-Y",
    apply_rest_pose: bool = True,
) -> Tuple[bool, str]:
    """Pose limbs into SAS CT A-pose in Pose Mode, optionally applying as Rest Pose."""
    if not armature_obj or armature_obj.type != "ARMATURE":
        return False, "No valid target armature."

    meshes = get_armature_meshes(armature_obj)
    if apply_rest_pose:
        sk_meshes = [m.name for m in meshes if m.data.shape_keys and len(m.data.shape_keys.key_blocks) > 0]
        if sk_meshes:
            return (
                False,
                f"Cannot apply Rest Pose automatically because mesh(es) {', '.join(sk_meshes)} have Shape Keys. "
                "Keep 'Pose-Aware Orientation' enabled (no mesh deformation needed) or bake/remove Shape Keys first.",
            )

    rot_face = get_facing_rotation(facing)
    bpy.context.view_layer.objects.active = armature_obj
    bpy.ops.object.mode_set(mode="POSE")

    mw3 = armature_obj.matrix_world.to_3x3().normalized()
    inv_mw3 = mw3.inverted()

    # Clear previous pose rotations so we start clean
    for pb in armature_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion()
    bpy.context.view_layer.update()

    # Limb chain targets to align to CT A-pose
    limb_steps = []
    for side in ("L", "R"):
        limb_steps.extend([
            (f"clavicle_{side}", f"arm_upper_{side}"),
            (f"arm_upper_{side}", f"arm_lower_{side}"),
            (f"arm_lower_{side}", f"hand_{side}"),
            (f"leg_upper_{side}", f"leg_lower_{side}"),
            (f"leg_lower_{side}", f"ankle_{side}"),
        ])

    posed = 0
    for p_ct, c_ct in limb_steps:
        p_name = bone_lookup.get(p_ct)
        c_name = bone_lookup.get(c_ct)
        if not p_name or not c_name:
            continue
        pb = armature_obj.pose.bones.get(p_name)
        cb = armature_obj.pose.bones.get(c_name)
        if not pb or not cb:
            continue

        cur_dir_w = (mw3 @ (cb.head - pb.head)).normalized()
        if cur_dir_w.length < 1e-5:
            continue
        target_dir_w = _g_dir(p_ct, c_ct, rot_face)
        q_w = _swing_quat(cur_dir_w, target_dir_w)
        q_arm = (inv_mw3 @ q_w.to_matrix() @ mw3).to_quaternion()

        new_mat = pb.matrix.copy()
        loc = new_mat.translation.copy()
        rot_part = (q_arm.to_matrix() @ new_mat.to_3x3()).to_4x4()
        rot_part.translation = loc
        pb.matrix = rot_part
        bpy.context.view_layer.update()
        posed += 1

    if not apply_rest_pose:
        bpy.ops.object.mode_set(mode="OBJECT")
        return True, f"Posed {posed} limb bones to CT A-pose in Pose Mode (Rest Pose not applied)."

    # Bake pose into meshes and apply as rest pose
    bpy.ops.object.mode_set(mode="OBJECT")
    for m in meshes:
        arm_mods = [mod for mod in m.modifiers if mod.type == "ARMATURE" and mod.object == armature_obj]
        if not arm_mods:
            continue
        bpy.context.view_layer.objects.active = m
        for mod in arm_mods:
            mod_name = mod.name
            use_vg = mod.use_vertex_groups
            use_env = mod.use_bone_envelopes
            use_deform_preserve = mod.use_deform_preserve_volume
            bpy.ops.object.modifier_apply(modifier=mod_name)
            new_mod = m.modifiers.new(name=mod_name, type="ARMATURE")
            new_mod.object = armature_obj
            new_mod.use_vertex_groups = use_vg
            new_mod.use_bone_envelopes = use_env
            new_mod.use_deform_preserve_volume = use_deform_preserve

    bpy.context.view_layer.objects.active = armature_obj
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return True, f"Posed {posed} limb bones to CT A-pose and applied as Rest Pose."
