"""Golden Standard CS2 CT skeleton reference data, bone specifications, and export presets.

Reference world-space coordinates and axes extracted from GoldenStandardReference.blend
(CS2 SAS CT character facing -Y, Z-up, 0.7877 BU mesh height / 0.7078 BU head_0 Z).
"""

from dataclasses import dataclass
from typing import Tuple, Optional, Dict, List

# Exact SAS world-space dimensions in GoldenStandardReference.blend (at scene scale_length=2.5)
SAS_MESH_HEIGHT_BU = 0.7877
SAS_HEAD_Z_BU = 0.7078
SAS_PELVIS_Z_BU = 0.4282
SAS_SCALE_LENGTH = 2.5

# Exact CS2Ports FBX export operator settings
CS2_FBX_PRESET_SETTINGS = {
    "global_scale": 1.0,
    "apply_unit_scale": True,
    "apply_scale_options": "FBX_SCALE_ALL",
    "use_space_transform": True,
    "bake_space_transform": False,
    "object_types": {"ARMATURE", "MESH"},
    "use_mesh_modifiers": True,
    "use_mesh_modifiers_render": True,
    "mesh_smooth_type": "OFF",
    "colors_type": "SRGB",
    "prioritize_active_color": False,
    "use_subsurf": False,
    "use_mesh_edges": False,
    "use_tspace": False,
    "use_triangles": False,
    "use_custom_props": False,
    "add_leaf_bones": False,
    "primary_bone_axis": "Y",
    "secondary_bone_axis": "X",
    "use_armature_deform_only": False,
    "armature_nodetype": "NULL",
    "bake_anim": False,
    "path_mode": "AUTO",
    "embed_textures": False,
    "batch_mode": "OFF",
    "axis_forward": "-Y",
    "axis_up": "Z",
}

POLYCOUNT_WARN_TRIANGLES = 35000


@dataclass(frozen=True)
class CTBoneSpec:
    """Specification for a single CS2 CT skeleton bone."""
    name: str
    category: str          # UI category filter
    region: str            # 'SPINE_HEAD', 'ARMS', 'LEGS', 'OTHER' (for _c scoping)
    required: bool         # True if required body bone
    side: str              # 'C', 'L', 'R'
    parent: Optional[str]
    primary_child: Optional[str] = None
    fallback_child: Optional[str] = None
    twist_of: Optional[str] = None
    description: str = ""
    short_c_name: Optional[str] = None  # e.g. neck_c / head_c option


CATEGORIES = [
    ("ALL", "All Bones", "Show all mappable CS2 CT bones"),
    ("REQUIRED", "Required Only", "Show required body bones only"),
    ("CORE_SPINE", "Spine & Root", "Root motion, pelvis, and spine"),
    ("HEAD_EYES", "Head & Eyes", "Neck, head, twist, and eye bones"),
    ("ARM_L", "Left Arm", "Left clavicle, upper/lower arm, hand, scapula"),
    ("ARM_R", "Right Arm", "Right clavicle, upper/lower arm, hand, scapula"),
    ("FINGERS_L", "Left Fingers", "Left hand fingers (meta and phalanges)"),
    ("FINGERS_R", "Right Fingers", "Right hand fingers (meta and phalanges)"),
    ("LEG_L", "Left Leg", "Left thigh, knee/calf, ankle, ball"),
    ("LEG_R", "Right Leg", "Right thigh, knee/calf, ankle, ball"),
    ("TWISTS", "Twists & Jiggles", "Optional twist bones and weapon/jiggle bones"),
]


def _build_ct_bone_specs() -> List[CTBoneSpec]:
    specs: List[CTBoneSpec] = [
        # Root & Spine
        CTBoneSpec("root_motion", "CORE_SPINE", "OTHER", False, "C", None, "pelvis", description="Root bone at origin (optional; re-added by CS2 if missing)"),
        CTBoneSpec("pelvis", "CORE_SPINE", "SPINE_HEAD", True, "C", "root_motion", "spine_0", description="Hips / Pelvis (required)"),
        CTBoneSpec("spine_0", "CORE_SPINE", "SPINE_HEAD", True, "C", "pelvis", "spine_1", description="Lower spine (required; split from pelvis if missing)"),
        CTBoneSpec("spine_1", "CORE_SPINE", "SPINE_HEAD", True, "C", "spine_0", "spine_2", description="Mid spine (required)"),
        CTBoneSpec("spine_2", "CORE_SPINE", "SPINE_HEAD", True, "C", "spine_1", "spine_3", description="Upper spine / Chest (required)"),
        CTBoneSpec("spine_3", "CORE_SPINE", "SPINE_HEAD", True, "C", "spine_2", "neck_0", description="Upper chest (required; split from spine_2 if missing)"),

        # Head & Eyes
        CTBoneSpec("neck_0", "HEAD_EYES", "SPINE_HEAD", True, "C", "spine_3", "head_0", description="Neck (required)", short_c_name="neck_c"),
        CTBoneSpec("head_0", "HEAD_EYES", "SPINE_HEAD", True, "C", "neck_0", None, description="Head (required; Y points forward)", short_c_name="head_c"),
        CTBoneSpec("head_0_TWIST", "HEAD_EYES", "SPINE_HEAD", False, "C", "neck_0", None, twist_of="neck_0", description="Head/neck twist (optional)"),
        CTBoneSpec("eyeball_l", "HEAD_EYES", "OTHER", False, "L", "head_0", None, description="Left eyeball (optional)"),
        CTBoneSpec("eyeball_r", "HEAD_EYES", "OTHER", False, "R", "head_0", None, description="Right eyeball (optional)"),
        CTBoneSpec("eye_target", "HEAD_EYES", "OTHER", False, "C", "head_0", None, description="Eye look target (optional)"),

        # Left Arm
        CTBoneSpec("clavicle_L", "ARM_L", "ARMS", True, "L", "spine_3", "arm_upper_L", description="Left clavicle / shoulder (required)"),
        CTBoneSpec("arm_upper_L", "ARM_L", "ARMS", True, "L", "clavicle_L", "arm_lower_L", description="Left upper arm (required)"),
        CTBoneSpec("arm_lower_L", "ARM_L", "ARMS", True, "L", "arm_upper_L", "hand_L", description="Left forearm (required)"),
        CTBoneSpec("hand_L", "ARM_L", "ARMS", True, "L", "arm_lower_L", "finger_middle_meta_L", "finger_middle_0_L", description="Left hand / wrist (required)"),
        CTBoneSpec("scapula_L", "ARM_L", "ARMS", False, "L", "clavicle_L", None, description="Left scapula helper (optional)"),

        # Right Arm
        CTBoneSpec("clavicle_R", "ARM_R", "ARMS", True, "R", "spine_3", "arm_upper_R", description="Right clavicle / shoulder (required)"),
        CTBoneSpec("arm_upper_R", "ARM_R", "ARMS", True, "R", "clavicle_R", "arm_lower_R", description="Right upper arm (required)"),
        CTBoneSpec("arm_lower_R", "ARM_R", "ARMS", True, "R", "arm_upper_R", "hand_R", description="Right forearm (required)"),
        CTBoneSpec("hand_R", "ARM_R", "ARMS", True, "R", "arm_lower_R", "finger_middle_meta_R", "finger_middle_0_R", description="Right hand / wrist (required)"),
        CTBoneSpec("scapula_R", "ARM_R", "ARMS", False, "R", "clavicle_R", None, description="Right scapula helper (optional)"),

        # Left Leg
        CTBoneSpec("leg_upper_L", "LEG_L", "LEGS", True, "L", "pelvis", "leg_lower_L", description="Left thigh (required)"),
        CTBoneSpec("leg_lower_L", "LEG_L", "LEGS", True, "L", "leg_upper_L", "ankle_L", description="Left shin / calf (required)"),
        CTBoneSpec("ankle_L", "LEG_L", "LEGS", True, "L", "leg_lower_L", "ball_L", description="Left ankle / foot (required)"),
        CTBoneSpec("ball_L", "LEG_L", "LEGS", False, "L", "ankle_L", None, description="Left toe / ball (optional)"),

        # Right Leg
        CTBoneSpec("leg_upper_R", "LEG_R", "LEGS", True, "R", "pelvis", "leg_lower_R", description="Right thigh (required)"),
        CTBoneSpec("leg_lower_R", "LEG_R", "LEGS", True, "R", "leg_upper_R", "ankle_R", description="Right shin / calf (required)"),
        CTBoneSpec("ankle_R", "LEG_R", "LEGS", True, "R", "leg_lower_R", "ball_R", description="Right ankle / foot (required)"),
        CTBoneSpec("ball_R", "LEG_R", "LEGS", False, "R", "ankle_R", None, description="Right toe / ball (optional)"),
    ]

    # Fingers L and R
    for side, cat in (("L", "FINGERS_L"), ("R", "FINGERS_R")):
        # Thumb (0, 1, 2)
        specs.extend([
            CTBoneSpec(f"finger_thumb_0_{side}", cat, "ARMS", True, side, f"hand_{side}", f"finger_thumb_1_{side}", description=f"{side} thumb proximal (required)"),
            CTBoneSpec(f"finger_thumb_1_{side}", cat, "ARMS", True, side, f"finger_thumb_0_{side}", f"finger_thumb_2_{side}", description=f"{side} thumb middle (required)"),
            CTBoneSpec(f"finger_thumb_2_{side}", cat, "ARMS", True, side, f"finger_thumb_1_{side}", None, description=f"{side} thumb distal (required)"),
        ])
        for finger in ("index", "middle", "ring", "pinky"):
            specs.extend([
                CTBoneSpec(f"finger_{finger}_meta_{side}", cat, "ARMS", False, side, f"hand_{side}", f"finger_{finger}_0_{side}", description=f"{side} {finger} metacarpal (optional)"),
                CTBoneSpec(f"finger_{finger}_0_{side}", cat, "ARMS", True, side, f"finger_{finger}_meta_{side}", f"finger_{finger}_1_{side}", description=f"{side} {finger} proximal (required)"),
                CTBoneSpec(f"finger_{finger}_1_{side}", cat, "ARMS", True, side, f"finger_{finger}_0_{side}", f"finger_{finger}_2_{side}", description=f"{side} {finger} middle (required)"),
                CTBoneSpec(f"finger_{finger}_2_{side}", cat, "ARMS", True, side, f"finger_{finger}_1_{side}", None, description=f"{side} {finger} distal (required)"),
            ])

    # Twists & Weapon/Jiggle helpers
    specs.extend([
        CTBoneSpec("arm_upper_L_TWIST", "TWISTS", "ARMS", False, "L", "arm_upper_L", twist_of="arm_upper_L", description="Left upper arm twist 0 (optional)"),
        CTBoneSpec("arm_upper_L_TWIST1", "TWISTS", "ARMS", False, "L", "arm_upper_L", twist_of="arm_upper_L", description="Left upper arm twist 1 (optional)"),
        CTBoneSpec("arm_lower_L_TWIST", "TWISTS", "ARMS", False, "L", "arm_lower_L", twist_of="arm_lower_L", description="Left forearm twist 0 (optional)"),
        CTBoneSpec("arm_lower_L_TWIST1", "TWISTS", "ARMS", False, "L", "arm_lower_L", twist_of="arm_lower_L", description="Left forearm twist 1 (optional)"),
        CTBoneSpec("arm_upper_R_TWIST", "TWISTS", "ARMS", False, "R", "arm_upper_R", twist_of="arm_upper_R", description="Right upper arm twist 0 (optional)"),
        CTBoneSpec("arm_upper_R_TWIST1", "TWISTS", "ARMS", False, "R", "arm_upper_R", twist_of="arm_upper_R", description="Right upper arm twist 1 (optional)"),
        CTBoneSpec("arm_lower_R_TWIST", "TWISTS", "ARMS", False, "R", "arm_lower_R", twist_of="arm_lower_R", description="Right forearm twist 0 (optional)"),
        CTBoneSpec("arm_lower_R_TWIST1", "TWISTS", "ARMS", False, "R", "arm_lower_R", twist_of="arm_lower_R", description="Right forearm twist 1 (optional)"),
        CTBoneSpec("leg_upper_L_TWIST", "TWISTS", "LEGS", False, "L", "leg_upper_L", twist_of="leg_upper_L", description="Left thigh twist 0 (optional)"),
        CTBoneSpec("leg_upper_L_TWIST1", "TWISTS", "LEGS", False, "L", "leg_upper_L", twist_of="leg_upper_L", description="Left thigh twist 1 (optional)"),
        CTBoneSpec("leg_upper_R_TWIST", "TWISTS", "LEGS", False, "R", "leg_upper_R", twist_of="leg_upper_R", description="Right thigh twist 0 (optional)"),
        CTBoneSpec("leg_upper_R_TWIST1", "TWISTS", "LEGS", False, "R", "leg_upper_R", twist_of="leg_upper_R", description="Right thigh twist 1 (optional)"),
        CTBoneSpec("jiggle_primary", "TWISTS", "OTHER", False, "C", "spine_3", None, description="Primary weapon sling bone on back (optional)"),
        CTBoneSpec("wpnPivot", "TWISTS", "OTHER", False, "C", "root_motion", "wpn", description="Weapon pivot bone (optional)"),
        CTBoneSpec("wpn", "TWISTS", "OTHER", False, "C", "wpnPivot", None, description="Weapon attachment bone (optional)"),
    ])
    return specs


CT_BONE_SPECS: List[CTBoneSpec] = _build_ct_bone_specs()
CT_SPEC_BY_NAME: Dict[str, CTBoneSpec] = {s.name: s for s in CT_BONE_SPECS}

GOLDEN_BONES = {'root_motion': {'parent': None, 'head': [0.0, 0.0, 0.0], 'tail': [-0.0, 0.0, 0.509], 'x': [1.0, 0.0, 0.0], 'y': [-0.0, 0.0, 1.0], 'z': [0.0, -1.0, 0.0]}, 'pelvis': {'parent': 'root_motion', 'head': [-0.0, 0.0285, 0.4282], 'tail': [0.0, -0.0103, 0.4282], 'x': [-0.0, 0.0, 1.0], 'y': [0.0, -1.0, 0.0], 'z': [1.0, 0.0, 0.0]}, 'spine_0': {'parent': 'pelvis', 'head': [-0.0, 0.0276, 0.4376], 'tail': [0.0, -0.0128, 0.4329], 'x': [-0.0, -0.1152, 0.9933], 'y': [0.0, -0.9933, -0.1152], 'z': [1.0, 0.0, 0.0]}, 'spine_1': {'parent': 'spine_0', 'head': [-0.0, 0.0229, 0.478], 'tail': [0.0, -0.0245, 0.4781], 'x': [-0.0, 0.0018, 1.0], 'y': [0.0, -1.0, 0.0018], 'z': [1.0, 0.0, 0.0]}, 'spine_2': {'parent': 'spine_1', 'head': [-0.0, 0.023, 0.5254], 'tail': [0.0, -0.0514, 0.5394], 'x': [-0.0, 0.1841, 0.9829], 'y': [0.0, -0.9829, 0.1841], 'z': [1.0, 0.0, 0.0]}, 'spine_3': {'parent': 'spine_2', 'head': [-0.0, 0.0347, 0.5878], 'tail': [0.0, -0.0363, 0.5836], 'x': [-0.0, -0.0592, 0.9982], 'y': [0.0, -0.9982, -0.0592], 'z': [1.0, 0.0, 0.0]}, 'neck_0': {'parent': 'spine_3', 'head': [-0.0, 0.0309, 0.6529], 'tail': [0.0, -0.0093, 0.6403], 'x': [-0.0, -0.2987, 0.9544], 'y': [0.0, -0.9544, -0.2987], 'z': [1.0, 0.0, 0.0]}, 'head_0': {'parent': 'neck_0', 'head': [-0.0, 0.0136, 0.7078], 'tail': [0.0, -0.3453, 0.7078], 'x': [-0.0, 0.0, 1.0], 'y': [0.0, -1.0, 0.0], 'z': [1.0, 0.0, 0.0]}, 'eyeball_l': {'parent': 'head_0', 'head': [0.0127, -0.018, 0.7257], 'tail': [0.3716, -0.018, 0.7257], 'x': [0.0, -1.0, 0.0], 'y': [1.0, 0.0, 0.0], 'z': [-0.0, 0.0, 1.0]}, 'eyeball_r': {'parent': 'head_0', 'head': [-0.0127, -0.018, 0.7257], 'tail': [0.3463, -0.018, 0.7257], 'x': [0.0, -1.0, 0.0], 'y': [1.0, 0.0, 0.0], 'z': [-0.0, 0.0, 1.0]}, 'eye_target': {'parent': 'head_0', 'head': [0.0, -0.9864, 0.7078], 'tail': [0.359, -0.9864, 0.7078], 'x': [0.0, -1.0, 0.0], 'y': [1.0, 0.0, 0.0], 'z': [-0.0, 0.0, 1.0]}, 'jiggle_hood': {'parent': 'neck_0', 'head': [-0.0001, 0.0645, 0.6741], 'tail': [0.0011, 0.0692, 0.7159], 'x': [-0.9984, 0.0515, 0.022], 'y': [0.0277, 0.1128, 0.9932], 'z': [0.0487, 0.9923, -0.114]}, 'head_0_TWIST': {'parent': 'neck_0', 'head': [-0.0, 0.0223, 0.6804], 'tail': [0.0, -0.0179, 0.6678], 'x': [-0.0, -0.2987, 0.9544], 'y': [0.0, -0.9544, -0.2987], 'z': [1.0, 0.0, 0.0]}, 'clavicle_L': {'parent': 'spine_3', 'head': [0.0127, 0.0022, 0.6291], 'tail': [0.0422, -0.0561, 0.6228], 'x': [0.869, 0.4592, -0.1842], 'y': [0.4492, -0.8884, -0.0952], 'z': [-0.2073, -0.0, -0.9783]}, 'arm_upper_L': {'parent': 'clavicle_L', 'head': [0.0718, 0.0334, 0.6166], 'tail': [0.0673, -0.0439, 0.6029], 'x': [0.6381, 0.0984, -0.7636], 'y': [-0.0566, -0.9831, -0.1741], 'z': [-0.7679, 0.1543, -0.6217]}, 'arm_lower_L': {'parent': 'arm_upper_L', 'head': [0.147, 0.045, 0.5265], 'tail': [0.1247, -0.0247, 0.5368], 'x': [0.5649, -0.2945, -0.7708], 'y': [-0.302, -0.9431, 0.1389], 'z': [-0.7679, 0.1543, -0.6217]}, 'hand_L': {'parent': 'arm_lower_L', 'head': [0.2096, 0.0124, 0.4411], 'tail': [0.1969, 0.0146, 0.4326], 'x': [0.5124, -0.2247, -0.8288], 'y': [-0.8235, 0.145, -0.5485], 'z': [0.2434, 0.9636, -0.1107]}, 'finger_middle_meta_L': {'parent': 'hand_L', 'head': [0.2167, 0.0066, 0.4314], 'tail': [0.1951, 0.0116, 0.4142], 'x': [0.5703, -0.2424, -0.7848], 'y': [-0.7697, 0.1761, -0.6137], 'z': [0.287, 0.9541, -0.0861]}, 'finger_middle_0_L': {'parent': 'finger_middle_meta_L', 'head': [0.2327, -0.0002, 0.4094], 'tail': [0.2149, 0.0045, 0.4042], 'x': [0.2396, -0.1551, -0.9584], 'y': [-0.9311, 0.2428, -0.2721], 'z': [0.2749, 0.9576, -0.0862]}, 'finger_middle_1_L': {'parent': 'finger_middle_0_L', 'head': [0.2373, -0.0031, 0.391], 'tail': [0.2229, 0.0012, 0.3923], 'x': [-0.1079, -0.0622, -0.9922], 'y': [-0.9544, 0.2858, 0.0859], 'z': [0.2782, 0.9563, -0.0902]}, 'finger_middle_2_L': {'parent': 'finger_middle_1_L', 'head': [0.2357, -0.0041, 0.376], 'tail': [0.2218, 0.0005, 0.3801], 'x': [-0.2855, 0.0004, -0.9584], 'y': [-0.9134, 0.3026, 0.2722], 'z': [0.2901, 0.9531, -0.086]}, 'finger_pinky_meta_L': {'parent': 'hand_L', 'head': [0.2165, 0.0195, 0.428], 'tail': [0.1984, 0.0163, 0.4164], 'x': [0.5246, 0.0907, -0.8465], 'y': [-0.8335, -0.1477, -0.5323], 'z': [-0.1733, 0.9849, -0.0019]}, 'finger_pinky_0_L': {'parent': 'finger_pinky_meta_L', 'head': [0.2279, 0.0214, 0.4096], 'tail': [0.2125, 0.0172, 0.4046], 'x': [0.2932, 0.0656, -0.9538], 'y': [-0.919, -0.2558, -0.3001], 'z': [-0.2637, 0.9645, -0.0147]}, 'finger_pinky_1_L': {'parent': 'finger_pinky_0_L', 'head': [0.2328, 0.0225, 0.3936], 'tail': [0.2248, 0.0204, 0.3937], 'x': [0.0019, -0.0242, -0.9997], 'y': [-0.9646, -0.2638, 0.0045], 'z': [-0.2638, 0.9643, -0.0239]}, 'finger_pinky_2_L': {'parent': 'finger_pinky_1_L', 'head': [0.2328, 0.0223, 0.3854], 'tail': [0.2247, 0.0205, 0.386], 'x': [-0.0749, -0.0253, -0.9969], 'y': [-0.9728, -0.2178, 0.0786], 'z': [-0.2191, 0.9757, -0.0083]}, 'finger_index_meta_L': {'parent': 'hand_L', 'head': [0.2141, 0.0002, 0.4328], 'tail': [0.1949, 0.0103, 0.4139], 'x': [0.5134, -0.4217, -0.7473], 'y': [-0.6681, 0.3501, -0.6566], 'z': [0.5385, 0.8364, -0.102]}, 'finger_index_0_L': {'parent': 'finger_index_meta_L', 'head': [0.2288, -0.0118, 0.4113], 'tail': [0.2119, -0.0046, 0.4062], 'x': [0.2017, -0.2099, -0.9567], 'y': [-0.8841, 0.3814, -0.27], 'z': [0.4216, 0.9003, -0.1086]}, 'finger_index_1_L': {'parent': 'finger_index_0_L', 'head': [0.2326, -0.0159, 0.3931], 'tail': [0.221, -0.0102, 0.3943], 'x': [-0.1319, -0.0583, -0.9895], 'y': [-0.897, 0.4319, 0.0941], 'z': [0.4219, 0.9, -0.1093]}, 'finger_index_2_L': {'parent': 'finger_index_1_L', 'head': [0.2309, -0.0166, 0.3802], 'tail': [0.2195, -0.0109, 0.3829], 'x': [-0.2306, -0.0086, -0.973], 'y': [-0.8756, 0.4379, 0.2037], 'z': [0.4244, 0.899, -0.1085]}, 'finger_thumb_0_L': {'parent': 'hand_L', 'head': [0.2078, -0.0021, 0.4287], 'tail': [0.2135, 0.011, 0.4168], 'x': [-0.0579, -0.6611, -0.7481], 'y': [0.307, 0.7012, -0.6435], 'z': [0.9499, -0.267, 0.1624]}, 'finger_thumb_1_L': {'parent': 'finger_thumb_0_L', 'head': [0.2067, -0.0143, 0.4148], 'tail': [0.2111, -0.0008, 0.4108], 'x': [0.0811, -0.3112, -0.9469], 'y': [0.2977, 0.9142, -0.2749], 'z': [0.9512, -0.2596, 0.1667]}, 'finger_thumb_2_L': {'parent': 'finger_thumb_1_L', 'head': [0.2079, -0.0189, 0.4009], 'tail': [0.2116, -0.0046, 0.4009], 'x': [0.1507, -0.0384, -0.9878], 'y': [0.2531, 0.9675, 0.001], 'z': [0.9556, -0.2501, 0.1556]}, 'finger_ring_meta_L': {'parent': 'hand_L', 'head': [0.2173, 0.0128, 0.4303], 'tail': [0.1967, 0.0164, 0.4158], 'x': [0.5633, -0.0876, -0.8216], 'y': [-0.8096, 0.1403, -0.57], 'z': [0.1652, 0.9862, 0.0082]}, 'finger_ring_0_L': {'parent': 'finger_ring_meta_L', 'head': [0.2316, 0.0106, 0.4094], 'tail': [0.2134, 0.0119, 0.4049], 'x': [0.2383, -0.0088, -0.9711], 'y': [-0.9686, 0.07, -0.2384], 'z': [0.0701, 0.9975, 0.0081]}, 'finger_ring_1_L': {'parent': 'finger_ring_0_L', 'head': [0.2361, 0.0104, 0.3911], 'tail': [0.2231, 0.0113, 0.3934], 'x': [-0.1688, 0.0202, -0.9854], 'y': [-0.9832, 0.0674, 0.1698], 'z': [0.0699, 0.9975, 0.0085]}, 'finger_ring_2_L': {'parent': 'finger_ring_1_L', 'head': [0.2339, 0.0107, 0.3781], 'tail': [0.221, 0.0115, 0.3809], 'x': [-0.2089, 0.0223, -0.9777], 'y': [-0.9755, 0.0651, 0.2099], 'z': [0.0683, 0.9976, 0.0081]}, 'arm_lower_L_TWIST': {'parent': 'arm_lower_L', 'head': [0.1679, 0.0341, 0.4981], 'tail': [0.1442, -0.0353, 0.5072], 'x': [0.5649, -0.2945, -0.7708], 'y': [-0.3207, -0.9391, 0.1237], 'z': [-0.7603, 0.1773, -0.6249]}, 'arm_lower_L_TWIST1': {'parent': 'arm_lower_L', 'head': [0.1888, 0.0232, 0.4696], 'tail': [0.1651, -0.0461, 0.4787], 'x': [0.5649, -0.2945, -0.7708], 'y': [-0.3207, -0.9391, 0.1237], 'z': [-0.7603, 0.1773, -0.6249]}, 'arm_upper_L_TWIST': {'parent': 'arm_upper_L', 'head': [0.0969, 0.0373, 0.5866], 'tail': [0.096, -0.0406, 0.5758], 'x': [0.6381, 0.0984, -0.7636], 'y': [-0.0112, -0.9905, -0.1371], 'z': [-0.7699, 0.096, -0.6309]}, 'arm_upper_L_TWIST1': {'parent': 'arm_upper_L', 'head': [0.1219, 0.0411, 0.5566], 'tail': [0.1193, -0.0365, 0.5443], 'x': [0.6381, 0.0984, -0.7636], 'y': [-0.0339, -0.9872, -0.1556], 'z': [-0.7692, 0.1252, -0.6266]}, 'scapula_L': {'parent': 'clavicle_L', 'head': [0.0671, 0.0333, 0.6377], 'tail': [0.0096, 0.0568, 0.6591], 'x': [-0.2385, 0.2675, -0.9336], 'y': [-0.8752, 0.3574, 0.326], 'z': [0.4209, 0.8948, 0.1489]}, 'clavicle_R': {'parent': 'spine_3', 'head': [-0.0127, 0.0022, 0.6291], 'tail': [0.0168, 0.0605, 0.6353], 'x': [0.869, -0.4592, 0.1842], 'y': [0.4492, 0.8884, 0.0952], 'z': [-0.2073, -0.0, 0.9783]}, 'arm_upper_R': {'parent': 'clavicle_R', 'head': [-0.0718, 0.0334, 0.6166], 'tail': [-0.0762, 0.1106, 0.6302], 'x': [0.6381, -0.0984, 0.7636], 'y': [-0.0566, 0.9831, 0.1741], 'z': [-0.7679, -0.1543, 0.6217]}, 'arm_lower_R': {'parent': 'arm_upper_R', 'head': [-0.147, 0.045, 0.5265], 'tail': [-0.1693, 0.1147, 0.5163], 'x': [0.5649, 0.2945, 0.7708], 'y': [-0.302, 0.9431, -0.1389], 'z': [-0.7679, -0.1543, 0.6217]}, 'hand_R': {'parent': 'arm_lower_R', 'head': [-0.2096, 0.0124, 0.4411], 'tail': [-0.2224, 0.0101, 0.4496], 'x': [0.5124, 0.2247, 0.8288], 'y': [-0.8235, -0.145, 0.5485], 'z': [0.2434, -0.9636, 0.1107]}, 'finger_middle_meta_R': {'parent': 'hand_R', 'head': [-0.2167, 0.0066, 0.4314], 'tail': [-0.2383, 0.0017, 0.4486], 'x': [0.5703, 0.2424, 0.7848], 'y': [-0.7697, -0.1761, 0.6137], 'z': [0.287, -0.9541, 0.0861]}, 'finger_middle_0_R': {'parent': 'finger_middle_meta_R', 'head': [-0.2327, -0.0002, 0.4094], 'tail': [-0.2506, -0.0048, 0.4146], 'x': [0.2396, 0.1551, 0.9584], 'y': [-0.9311, -0.2428, 0.2721], 'z': [0.2749, -0.9576, 0.0862]}, 'finger_middle_1_R': {'parent': 'finger_middle_0_R', 'head': [-0.2373, -0.0031, 0.391], 'tail': [-0.2518, -0.0075, 0.3897], 'x': [-0.1079, 0.0622, 0.9922], 'y': [-0.9544, -0.2858, -0.0859], 'z': [0.2782, -0.9563, 0.0902]}, 'finger_middle_2_R': {'parent': 'finger_middle_1_R', 'head': [-0.2357, -0.0041, 0.376], 'tail': [-0.2496, -0.0087, 0.3718], 'x': [-0.2855, -0.0004, 0.9584], 'y': [-0.9134, -0.3026, -0.2722], 'z': [0.2901, -0.9531, 0.086]}, 'finger_pinky_meta_R': {'parent': 'hand_R', 'head': [-0.2165, 0.0195, 0.428], 'tail': [-0.2346, 0.0227, 0.4395], 'x': [0.5246, -0.0907, 0.8465], 'y': [-0.8335, 0.1477, 0.5323], 'z': [-0.1733, -0.9849, 0.0019]}, 'finger_pinky_0_R': {'parent': 'finger_pinky_meta_R', 'head': [-0.2279, 0.0214, 0.4096], 'tail': [-0.2432, 0.0257, 0.4146], 'x': [0.2932, -0.0656, 0.9538], 'y': [-0.919, 0.2558, 0.3001], 'z': [-0.2637, -0.9645, 0.0147]}, 'finger_pinky_1_R': {'parent': 'finger_pinky_0_R', 'head': [-0.2328, 0.0225, 0.3936], 'tail': [-0.2407, 0.0247, 0.3936], 'x': [0.0019, 0.0242, 0.9997], 'y': [-0.9646, 0.2638, -0.0046], 'z': [-0.2638, -0.9643, 0.0239]}, 'finger_pinky_2_R': {'parent': 'finger_pinky_1_R', 'head': [-0.2328, 0.0223, 0.3854], 'tail': [-0.2408, 0.0241, 0.3847], 'x': [-0.0749, 0.0253, 0.9969], 'y': [-0.9728, 0.2178, -0.0786], 'z': [-0.2191, -0.9757, 0.0083]}, 'finger_index_meta_R': {'parent': 'hand_R', 'head': [-0.2141, 0.0002, 0.4328], 'tail': [-0.2332, -0.0098, 0.4516], 'x': [0.5134, 0.4217, 0.7473], 'y': [-0.6681, -0.3501, 0.6566], 'z': [0.5385, -0.8364, 0.102]}, 'finger_index_0_R': {'parent': 'finger_index_meta_R', 'head': [-0.2288, -0.0118, 0.4113], 'tail': [-0.2456, -0.0191, 0.4165], 'x': [0.2017, 0.2099, 0.9567], 'y': [-0.8841, -0.3814, 0.27], 'z': [0.4216, -0.9003, 0.1086]}, 'finger_index_1_R': {'parent': 'finger_index_0_R', 'head': [-0.2326, -0.0159, 0.3931], 'tail': [-0.2443, -0.0215, 0.3919], 'x': [-0.1319, 0.0583, 0.9895], 'y': [-0.897, -0.4319, -0.0941], 'z': [0.4219, -0.9, 0.1093]}, 'finger_index_2_R': {'parent': 'finger_index_1_R', 'head': [-0.2309, -0.0166, 0.3802], 'tail': [-0.2423, -0.0223, 0.3776], 'x': [-0.2306, 0.0086, 0.973], 'y': [-0.8756, -0.4379, -0.2037], 'z': [0.4244, -0.899, 0.1085]}, 'finger_thumb_0_R': {'parent': 'hand_R', 'head': [-0.2078, -0.0021, 0.4287], 'tail': [-0.2021, -0.0151, 0.4407], 'x': [-0.0579, 0.6611, 0.7481], 'y': [0.307, -0.7012, 0.6435], 'z': [0.9499, 0.267, -0.1624]}, 'finger_thumb_1_R': {'parent': 'finger_thumb_0_R', 'head': [-0.2067, -0.0143, 0.4148], 'tail': [-0.2023, -0.0278, 0.4189], 'x': [0.0811, 0.3112, 0.9469], 'y': [0.2977, -0.9142, 0.2749], 'z': [0.9512, 0.2596, -0.1667]}, 'finger_thumb_2_R': {'parent': 'finger_thumb_1_R', 'head': [-0.2079, -0.0189, 0.4009], 'tail': [-0.2042, -0.0332, 0.4008], 'x': [0.1507, 0.0384, 0.9878], 'y': [0.2531, -0.9675, -0.001], 'z': [0.9556, 0.2501, -0.1556]}, 'finger_ring_meta_R': {'parent': 'hand_R', 'head': [-0.2173, 0.0128, 0.4303], 'tail': [-0.2379, 0.0092, 0.4448], 'x': [0.5633, 0.0876, 0.8216], 'y': [-0.8096, -0.1403, 0.57], 'z': [0.1652, -0.9862, -0.0082]}, 'finger_ring_0_R': {'parent': 'finger_ring_meta_R', 'head': [-0.2316, 0.0106, 0.4094], 'tail': [-0.2498, 0.0093, 0.4139], 'x': [0.2383, 0.0088, 0.9711], 'y': [-0.9686, -0.07, 0.2384], 'z': [0.0701, -0.9975, -0.0081]}, 'finger_ring_1_R': {'parent': 'finger_ring_0_R', 'head': [-0.2361, 0.0104, 0.3911], 'tail': [-0.2491, 0.0095, 0.3889], 'x': [-0.1688, -0.0202, 0.9854], 'y': [-0.9832, -0.0674, -0.1698], 'z': [0.0699, -0.9975, -0.0085]}, 'finger_ring_2_R': {'parent': 'finger_ring_1_R', 'head': [-0.2339, 0.0107, 0.3781], 'tail': [-0.2468, 0.0098, 0.3753], 'x': [-0.2089, -0.0223, 0.9777], 'y': [-0.9755, -0.0651, -0.2099], 'z': [0.0683, -0.9976, -0.0081]}, 'arm_lower_R_TWIST': {'parent': 'arm_lower_R', 'head': [-0.1679, 0.0341, 0.4981], 'tail': [-0.1909, 0.1037, 0.4884], 'x': [0.5649, 0.2945, 0.7708], 'y': [-0.3114, 0.9412, -0.1313], 'z': [-0.7641, -0.1658, 0.6234]}, 'arm_lower_R_TWIST1': {'parent': 'arm_lower_R', 'head': [-0.1888, 0.0232, 0.4696], 'tail': [-0.2124, 0.0926, 0.4605], 'x': [0.5649, 0.2945, 0.7708], 'y': [-0.3207, 0.9391, -0.1237], 'z': [-0.7603, -0.1773, 0.6249]}, 'arm_upper_R_TWIST': {'parent': 'arm_upper_R', 'head': [-0.0969, 0.0373, 0.5866], 'tail': [-0.0978, 0.1151, 0.5973], 'x': [0.6381, -0.0984, 0.7636], 'y': [-0.0112, 0.9905, 0.1371], 'z': [-0.7699, -0.096, 0.6309]}, 'arm_upper_R_TWIST1': {'parent': 'arm_upper_R', 'head': [-0.1219, 0.0411, 0.5566], 'tail': [-0.1242, 0.1188, 0.5684], 'x': [0.6381, -0.0984, 0.7636], 'y': [-0.0286, 0.9881, 0.1513], 'z': [-0.7694, -0.1184, 0.6277]}, 'scapula_R': {'parent': 'clavicle_R', 'head': [-0.0671, 0.0333, 0.6377], 'tail': [-0.1245, 0.0099, 0.6163], 'x': [-0.2384, -0.2675, 0.9336], 'y': [-0.8752, -0.3574, -0.3259], 'z': [0.4209, -0.8948, -0.1489]}, 'jiggle_primary': {'parent': 'spine_3', 'head': [-0.0678, 0.0869, 0.5297], 'tail': [-0.0275, 0.0295, 0.5413], 'x': [0.1065, -0.1254, -0.9864], 'y': [0.5675, -0.8069, 0.1638], 'z': [-0.8165, -0.5772, -0.0148]}, 'scap_AIMUP': {'parent': 'spine_3', 'head': [-0.0, 0.0608, 0.6622], 'tail': [-0.0, 0.0608, 0.7334], 'x': [1.0, 0.0, 0.0], 'y': [-0.0, 0.0, 1.0], 'z': [0.0, -1.0, 0.0]}, 'jiggle_front_micropouches': {'parent': 'spine_2', 'head': [0.0565, -0.0296, 0.5264], 'tail': [0.0625, -0.0236, 0.6016], 'x': [0.8163, 0.5671, -0.1102], 'y': [0.0798, 0.0782, 0.9937], 'z': [0.5721, -0.82, 0.0185]}, 'jiggle_radio': {'parent': 'spine_2', 'head': [0.0363, 0.0895, 0.5049], 'tail': [0.0322, 0.0932, 0.5803], 'x': [0.9977, 0.0439, 0.0517], 'y': [-0.0538, 0.048, 0.9974], 'z': [0.0413, -0.9979, 0.0503]}, 'jiggle_front_pouch_01': {'parent': 'spine_2', 'head': [-0.0837, -0.0171, 0.5222], 'tail': [-0.0777, -0.0112, 0.5974], 'x': [0.5431, -0.8394, 0.0224], 'y': [0.0798, 0.0782, 0.9937], 'z': [-0.8359, -0.5379, 0.1094]}, 'jiggle_front_pouch_02': {'parent': 'spine_2', 'head': [-0.0429, -0.0479, 0.5239], 'tail': [-0.0404, -0.0378, 0.5988], 'x': [0.92, -0.3913, 0.0224], 'y': [0.0327, 0.1337, 0.9905], 'z': [-0.3906, -0.9105, 0.1358]}, 'scap_R_AIMAT': {'parent': 'spine_2', 'head': [-0.0474, 0.0554, 0.5607], 'tail': [-0.0474, 0.0554, 0.6364], 'x': [1.0, 0.0, 0.0], 'y': [-0.0, 0.0, 1.0], 'z': [0.0, -1.0, 0.0]}, 'scap_L_AIMAT': {'parent': 'spine_2', 'head': [0.0474, 0.0554, 0.5607], 'tail': [0.0474, 0.0554, 0.6364], 'x': [1.0, 0.0, 0.0], 'y': [-0.0, 0.0, 1.0], 'z': [0.0, -1.0, 0.0]}, 'leg_upper_L': {'parent': 'pelvis', 'head': [0.0369, 0.0194, 0.3905], 'tail': [0.0097, 0.1211, 0.388], 'x': [0.0396, -0.0145, -0.9991], 'y': [-0.2588, 0.9656, -0.0242], 'z': [0.9651, 0.2595, 0.0345]}, 'leg_lower_L': {'parent': 'leg_upper_L', 'head': [0.044, 0.0168, 0.2117], 'tail': [-0.0003, 0.1793, 0.2293], 'x': [0.0061, 0.1095, -0.994], 'y': [-0.2617, 0.9595, 0.104], 'z': [0.9651, 0.2595, 0.0345]}, 'ankle_L': {'parent': 'leg_lower_L', 'head': [0.0451, 0.0354, 0.0433], 'tail': [0.0514, 0.0056, 0.0988], 'x': [0.2056, -0.8529, -0.4798], 'y': [0.1002, -0.4693, 0.8773], 'z': [-0.9735, -0.2285, -0.0111]}, 'ball_L': {'parent': 'ankle_L', 'head': [0.0581, -0.0186, 0.0129], 'tail': [0.0574, -0.0188, 0.0762], 'x': [0.2285, -0.9736, 0.0], 'y': [-0.0108, -0.0025, 0.9999], 'z': [-0.9735, -0.2285, -0.0111]}, 'leg_upper_L_TWIST': {'parent': 'leg_upper_L', 'head': [0.0393, 0.0185, 0.3309], 'tail': [0.0121, 0.1202, 0.3284], 'x': [0.0396, -0.0145, -0.9991], 'y': [-0.2588, 0.9656, -0.0242], 'z': [0.9651, 0.2595, 0.0345]}, 'leg_upper_L_TWIST1': {'parent': 'leg_upper_L', 'head': [0.0417, 0.0177, 0.2713], 'tail': [0.0144, 0.1193, 0.2687], 'x': [0.0396, -0.0145, -0.9991], 'y': [-0.2588, 0.9656, -0.0242], 'z': [0.9651, 0.2595, 0.0345]}, 'jiggle_climbinggear_01': {'parent': 'leg_upper_L', 'head': [0.074, -0.0153, 0.428], 'tail': [0.0692, -0.0123, 0.4562], 'x': [0.9135, -0.3579, 0.1936], 'y': [-0.1672, 0.1035, 0.9805], 'z': [-0.3709, -0.928, 0.0347]}, 'jiggle_climbinggear_02': {'parent': 'jiggle_climbinggear_01', 'head': [0.0816, -0.0197, 0.4006], 'tail': [0.0768, -0.0168, 0.4288], 'x': [0.9135, -0.3579, 0.1936], 'y': [-0.1672, 0.1035, 0.9805], 'z': [-0.3709, -0.928, 0.0347]}, 'leg_upper_R': {'parent': 'pelvis', 'head': [-0.0369, 0.0194, 0.3905], 'tail': [-0.0645, -0.0835, 0.3931], 'x': [0.0396, 0.0145, 0.9991], 'y': [-0.2588, -0.9656, 0.0242], 'z': [0.9651, -0.2595, -0.0345]}, 'leg_lower_R': {'parent': 'leg_upper_R', 'head': [-0.044, 0.0168, 0.2117], 'tail': [-0.0884, -0.1457, 0.194], 'x': [0.0061, -0.1095, 0.994], 'y': [-0.2617, -0.9595, -0.104], 'z': [0.9651, -0.2595, -0.0345]}, 'ankle_R': {'parent': 'leg_lower_R', 'head': [-0.0451, 0.0354, 0.0433], 'tail': [-0.0387, 0.0651, -0.0122], 'x': [0.2056, 0.8529, 0.4798], 'y': [0.1002, 0.4693, -0.8773], 'z': [-0.9735, 0.2285, 0.0111]}, 'ball_R': {'parent': 'ankle_R', 'head': [-0.0581, -0.0186, 0.0129], 'tail': [-0.0588, -0.0185, -0.0503], 'x': [0.2285, 0.9736, -0.0], 'y': [-0.0108, 0.0025, -0.9999], 'z': [-0.9735, 0.2285, 0.0111]}, 'leg_upper_R_TWIST': {'parent': 'leg_upper_R', 'head': [-0.0393, 0.0185, 0.3309], 'tail': [-0.0669, -0.0844, 0.3335], 'x': [0.0396, 0.0145, 0.9991], 'y': [-0.2588, -0.9656, 0.0242], 'z': [0.9651, -0.2595, -0.0345]}, 'leg_upper_R_TWIST1': {'parent': 'leg_upper_R', 'head': [-0.0417, 0.0177, 0.2713], 'tail': [-0.0693, -0.0853, 0.2739], 'x': [0.0396, 0.0145, 0.9991], 'y': [-0.2588, -0.9656, 0.0242], 'z': [0.9651, -0.2595, -0.0345]}, 'jiggle_holster': {'parent': 'leg_upper_R', 'head': [-0.0892, 0.0231, 0.3466], 'tail': [-0.1015, 0.0288, 0.4523], 'x': [0.039, -0.9976, 0.0578], 'y': [-0.1163, 0.0529, 0.9918], 'z': [-0.9924, -0.0454, -0.114]}, 'wpnPivot': {'parent': 'root_motion', 'head': [-0.0, 0.0347, 0.5878], 'tail': [-0.0, 0.0347, 1.1767], 'x': [1.0, 0.0, 0.0], 'y': [-0.0, 0.0, 1.0], 'z': [0.0, -1.0, 0.0]}, 'wpn': {'parent': 'wpnPivot', 'head': [0.0, 0.0, 0.0], 'tail': [-0.0, 0.0, 0.5888], 'x': [1.0, 0.0, 0.0], 'y': [-0.0, 0.0, 1.0], 'z': [0.0, -1.0, 0.0]}}
