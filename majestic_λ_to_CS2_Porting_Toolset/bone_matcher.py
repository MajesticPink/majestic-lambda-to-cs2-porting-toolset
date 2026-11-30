"""Auto-matching, missing-bone analysis, naming helpers, and non-ASCII sanitization."""

import re
from typing import Dict, List, Optional, Set, Tuple
from .reference_data import CT_BONE_SPECS, CT_SPEC_BY_NAME, CTBoneSpec

# Side detection helpers
_LEFT_TOKENS = ("_l", ".l", "-l", "left", "lt", "左")
_RIGHT_TOKENS = ("_r", ".r", "-r", "right", "rt", "右")

# Common CJK/Japanese bone term transliterations for readable ASCII sanitization
_CJK_TOKEN_MAP = {
    "左": "_L",
    "右": "_R",
    "頭": "head",
    "首": "neck",
    "髪": "hair",
    "毛": "hair",
    "前髪": "hair_front",
    "後髪": "hair_back",
    "横髪": "hair_side",
    "耳": "ear",
    "尾": "tail",
    "尻尾": "tail",
    "胸": "chest",
    "乳": "chest",
    "スカート": "skirt",
    "裙": "skirt",
    "リボン": "ribbon",
    "袖": "sleeve",
    "帯": "belt",
    "紐": "strap",
    "武器": "weapon",
    "剣": "sword",
    "マント": "cape",
    "羽": "wing",
    "翼": "wing",
    "目": "eye",
    "瞳": "pupil",
    "まぶた": "eyelid",
    "口": "mouth",
    "顎": "jaw",
    "舌": "tongue",
    "眉": "eyebrow",
    "先": "tip",
    "根": "root",
}

# Exact / normalized alias groups per CT bone (without side suffix, or full name)
_DIRECT_ALIASES: Dict[str, Tuple[str, ...]] = {
    "root_motion": ("root_motion", "root", "armature", "全ての親", "センター", "bip001", "bip01", "reference"),
    "pelvis": ("pelvis", "hips", "hip", "mixamorig:hips", "waist", "lower_body", "下半身", "グルーブ", "腰", "bip001_pelvis", "bip01_pelvis"),
    "spine_0": ("spine_0", "spine0", "spine", "spine_01", "spine1", "lower_spine", "abdomen", "上半身", "bip001_spine", "bip01_spine"),
    "spine_1": ("spine_1", "spine1", "spine_02", "spine2", "torso", "chest", "upper_body", "上半身2", "bip001_spine1", "bip01_spine1"),
    "spine_2": ("spine_2", "spine2", "spine_03", "spine3", "upperchest", "upper_chest", "chest", "上半身3", "bip001_spine2", "bip01_spine2"),
    "spine_3": ("spine_3", "spine3", "spine_04", "spine4", "upperchest", "upper_chest", "bip001_spine3", "bip01_spine3"),
    "neck_0": ("neck_0", "neck0", "neck", "neck_01", "neck1", "首", "bip001_neck", "bip01_neck"),
    "head_0": ("head_0", "head0", "head", "頭", "bip001_head", "bip01_head"),
    "head_0_TWIST": ("head_0_twist", "head_twist", "neck_twist", "neck_01_twist"),
    "eyeball_l": ("eyeball_l", "eye_l", "lefteye", "eye.l", "左目", "左眼球"),
    "eyeball_r": ("eyeball_r", "eye_r", "righteye", "eye.r", "右目", "右眼球"),
    "eye_target": ("eye_target", "eyetarget", "eyes_target", "両目"),
    "jiggle_primary": ("jiggle_primary", "primary_weapon", "weapon_back"),
    "wpnPivot": ("wpnpivot", "wpn_pivot", "weapon_pivot"),
    "wpn": ("wpn", "weapon", "weapon_attach"),
}

_SIDED_ALIASES: Dict[str, Tuple[str, ...]] = {
    "clavicle": ("clavicle", "shoulder", "collar", "collarbone", "collar_bone", "肩"),
    "arm_upper": ("arm_upper", "upperarm", "upper_arm", "arm", "shoulder_arm", "腕", "uparm", "up_arm"),
    "arm_lower": ("arm_lower", "lowerarm", "lower_arm", "forearm", "fore_arm", "elbow", "ひじ", "肘"),
    "hand": ("hand", "wrist", "手首", "手"),
    "scapula": ("scapula", "scap"),
    "leg_upper": ("leg_upper", "upperleg", "upper_leg", "upleg", "up_leg", "thigh", "足", "太もも"),
    "leg_lower": ("leg_lower", "lowerleg", "lower_leg", "leg", "calf", "shin", "knee", "ひざ", "膝", "すね"),
    "ankle": ("ankle", "foot", "足首", "足先"),
    "ball": ("ball", "toe", "toes", "toebase", "toe_base", "toe0", "つま先", "足先"),
}

_TWIST_ALIASES: Dict[str, Tuple[str, ...]] = {
    "arm_upper_L_TWIST": ("arm_upper_l_twist", "upperarm_twist_01_l", "upperarm_twist_l", "l_upperarm_twist", "arm_twist_l"),
    "arm_upper_L_TWIST1": ("arm_upper_l_twist1", "upperarm_twist_02_l", "upperarm_twist1_l", "l_upperarm_twist1"),
    "arm_lower_L_TWIST": ("arm_lower_l_twist", "lowerarm_twist_01_l", "forearm_twist_l", "l_forearm_twist", "handtwist_l"),
    "arm_lower_L_TWIST1": ("arm_lower_l_twist1", "lowerarm_twist_02_l", "forearm_twist1_l", "l_forearm_twist1"),
    "arm_upper_R_TWIST": ("arm_upper_r_twist", "upperarm_twist_01_r", "upperarm_twist_r", "r_upperarm_twist", "arm_twist_r"),
    "arm_upper_R_TWIST1": ("arm_upper_r_twist1", "upperarm_twist_02_r", "upperarm_twist1_r", "r_upperarm_twist1"),
    "arm_lower_R_TWIST": ("arm_lower_r_twist", "lowerarm_twist_01_r", "forearm_twist_r", "r_forearm_twist", "handtwist_r"),
    "arm_lower_R_TWIST1": ("arm_lower_r_twist1", "lowerarm_twist_02_r", "forearm_twist1_r", "r_forearm_twist1"),
    "leg_upper_L_TWIST": ("leg_upper_l_twist", "thigh_twist_01_l", "thigh_twist_l", "l_thigh_twist"),
    "leg_upper_L_TWIST1": ("leg_upper_l_twist1", "thigh_twist_02_l", "thigh_twist1_l", "l_thigh_twist1"),
    "leg_upper_R_TWIST": ("leg_upper_r_twist", "thigh_twist_01_r", "thigh_twist_r", "r_thigh_twist"),
    "leg_upper_R_TWIST1": ("leg_upper_r_twist1", "thigh_twist_02_r", "thigh_twist1_r", "r_thigh_twist1"),
}

_FINGER_KEYWORDS = {
    "thumb": ("thumb", "finger0", "finger_0", "親指", "拇指"),
    "index": ("index", "finger1", "finger_1", "人指", "人差", "食指"),
    "middle": ("middle", "finger2", "finger_2", "中指"),
    "ring": ("ring", "finger3", "finger_3", "薬指", "無名指"),
    "pinky": ("pinky", "little", "finger4", "finger_4", "小指"),
}


def strip_prefixes(name: str) -> str:
    """Strip common rigging prefixes/namespaces for normalized comparisons."""
    s = name.strip()
    for prefix in (
        "valvebiped:", "mixamorig:", "def-", "org-", "mch-",
        "j_bip_c_", "j_bip_l_", "j_bip_r_", "j_sec_",
        "bip001 ", "bip001_", "bip01 ", "bip01_",
        "bone_", "bn_", "ctr_", "skn_",
    ):
        if s.lower().startswith(prefix):
            s = s[len(prefix):]
    # Remove trailing _c only when checking base CS2 similarity
    return s


def detect_side(name: str) -> str:
    """Detect whether a bone name belongs to Left ('L'), Right ('R'), or Center ('C')."""
    low = name.lower()
    if "左" in name:
        return "L"
    if "右" in name:
        return "R"
    bip_side = re.match(
        r"^(?i:bip0?0?1[\s_]*)([lLrR])(?=$|[\s_]|[A-Z])",
        name,
    )
    if bip_side:
        return bip_side.group(1).upper()
    # Check VRM J_Bip_L_ / J_Bip_R_ or Bip001 L / Bip001 R or _l_ / _r_
    tokens = re.split(r"[\s._:/\-]+", low)
    if any(t in ("l", "left", "lt") for t in tokens):
        return "L"
    if any(t in ("r", "right", "rt") for t in tokens):
        return "R"
    if re.search(r"(^|[^a-z])(left|lt)([^a-z]|$)", low):
        return "L"
    if re.search(r"(^|[^a-z])(right|rt)([^a-z]|$)", low):
        return "R"
    # Handle camelCase LeftArm / RightArm
    if name.startswith("Left") or "Left" in name:
        return "L"
    if name.startswith("Right") or "Right" in name:
        return "R"
    return "C"


def opposite_side_name(name: str) -> Optional[str]:
    """Return a likely opposite-side bone name for common naming conventions."""
    def swapped(match) -> str:
        token = match.group("side")
        if token.lower() in ("left", "right"):
            opposite = "right" if token.lower() == "left" else "left"
            if token.isupper():
                return opposite.upper()
            if token.istitle():
                return opposite.title()
            return opposite
        if token.lower() in ("lt", "rt"):
            opposite = "rt" if token.lower() == "lt" else "lt"
        else:
            opposite = "r" if token.lower() == "l" else "l"
        return opposite.upper() if token.isupper() else opposite

    bip_pattern = re.compile(
        r"^(?P<prefix>bip0?0?1)(?P<separator>[\s_]*)(?P<side>[lr])(?=$|[\s_]|[a-z0-9])",
        re.IGNORECASE,
    )
    match = bip_pattern.search(name)
    if match:
        return bip_pattern.sub(
            lambda m: f"{m.group('prefix')}{m.group('separator')}{swapped(m)}",
            name,
            count=1,
        )

    delimited_pattern = re.compile(
        r"(?P<boundary>^|[\s._:/\-])(?P<side>left|right|lt|rt|l|r)(?=$|[\s._:/\-])",
        re.IGNORECASE,
    )
    match = delimited_pattern.search(name)
    if match:
        return delimited_pattern.sub(
            lambda m: f"{m.group('boundary')}{swapped(m)}",
            name,
            count=1,
        )

    camel_prefix_pattern = re.compile(
        r"^(?P<side>left|right)(?=[A-Z])",
        re.IGNORECASE,
    )
    match = camel_prefix_pattern.search(name)
    if match:
        return camel_prefix_pattern.sub(swapped, name, count=1)

    camel_suffix_pattern = re.compile(r"(?P<side>left|right)$", re.IGNORECASE)
    match = camel_suffix_pattern.search(name)
    if match and match.start() > 0 and name[match.start() - 1].isalnum():
        return camel_suffix_pattern.sub(swapped, name, count=1)

    return None


def normalize_for_match(name: str) -> str:
    """Normalize a bone name to lowercase alphanumeric+underscores without side tokens or _c."""
    s = name
    # Convert camelCase boundaries before lowercasing
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    s = s.lower()
    for ns in ("valvebiped:", "mixamorig:", "def-", "org-", "mch-", "j_bip_c_", "j_bip_l_", "j_bip_r_"):
        if s.startswith(ns):
            s = s[len(ns):]
    bip_prefix = re.match(r"^bip0?0?1[\s_]*", s)
    if bip_prefix:
        s = s[bip_prefix.end():]
        s = re.sub(r"^([lr])(?=[a-z])", r"\1_", s)
    if s.endswith("_c") and len(s) > 2:
        s = s[:-2]
    # Strip side markers
    tokens = [t for t in re.split(r"[\s._:/\-]+", s) if t]
    filtered = [t for t in tokens if t not in ("l", "r", "left", "right", "lt", "rt", "c")]
    joined = "_".join(filtered)
    # Remove Left/Right prefix/suffix glued to words
    joined = re.sub(r"^(left|right)_?", "", joined)
    joined = re.sub(r"_?(left|right)$", "", joined)
    joined = joined.replace("左", "").replace("右", "")
    return joined


def _match_finger_bone(
    ct_name: str,
    armature_bones: List[str],
    used: Set[str],
) -> Optional[str]:
    """Match a CT finger bone (meta, 0, 1, 2) against target armature bone names."""
    # Parse finger type, slot, side
    m = re.match(r"^finger_([a-z]+)_(meta|0|1|2)_([LR])$", ct_name)
    if not m:
        return None
    finger_kind, slot, side = m.group(1), m.group(2), m.group(3)
    keywords = _FINGER_KEYWORDS[finger_kind]

    # Build candidate bones on matching side containing the finger keyword
    candidates: List[Tuple[int, str]] = []
    for bname in armature_bones:
        if bname in used:
            continue
        if detect_side(bname) != side:
            continue
        low = bname.lower()
        # Exclude CS2/non-finger extras if unrelated
        if not any(kw in low or kw in bname for kw in keywords):
            continue
        # Biped special case: Finger0 = thumb (0, 01, 02); Finger1 = index (1, 11, 12)...
        bip_match = re.search(r"finger([0-4])([0-9]*)", low)
        if bip_match and finger_kind in ("thumb", "index", "middle", "ring", "pinky"):
            idx_map = {"thumb": "0", "index": "1", "middle": "2", "ring": "3", "pinky": "4"}
            if bip_match.group(1) != idx_map[finger_kind]:
                continue
            sub = bip_match.group(2)
            # Biped: '' -> 0, '1' -> 1, '2' -> 2 (or '0'->0, '1'->1, '2'->2)
            bip_slot = "0" if sub in ("", "0") else sub
            if bip_slot == slot:
                candidates.append((100, bname))
            continue

        # Exact CS2 match
        norm = normalize_for_match(bname)
        if norm == f"finger_{finger_kind}_{slot}":
            candidates.append((200, bname))
            continue

        # Metacarpal / carpal check
        is_meta = ("meta" in low or "carpal" in low or "palm" in low)
        if slot == "meta":
            if is_meta:
                candidates.append((150, bname))
            continue
        elif is_meta:
            continue

        # Extract trailing digit or phalanx index
        nums = re.findall(r"(\d+)", re.sub(r"finger_?[0-4]", "", low))
        if nums:
            n = int(nums[-1])
            # Determine if this rig indexes from 0 or 1 for this finger
            # Check all sibling bones matching this finger + side
            sibling_nums = []
            for sib in armature_bones:
                if detect_side(sib) == side and any(kw in sib.lower() or kw in sib for kw in keywords):
                    if any(w in sib.lower() for w in ("meta", "carpal", "palm")):
                        continue
                    sn = re.findall(r"(\d+)", re.sub(r"finger_?[0-4]", "", sib.lower()))
                    if sn:
                        sibling_nums.append(int(sn[-1]))
            min_n = min(sibling_nums) if sibling_nums else 0
            # Map 0-indexed (0,1,2) or 1-indexed (1,2,3) -> ('0','1','2')
            target_n = int(slot) + (1 if min_n >= 1 else 0)
            if n == target_n:
                score = 120 - abs(len(bname) - len(ct_name))
                candidates.append((score, bname))

    if candidates:
        candidates.sort(key=lambda x: -x[0])
        return candidates[0][1]
    return None


def auto_match_bones(armature_obj) -> Dict[str, str]:
    """Automatically map CS2 CT bones to best-matching bone names on target armature."""
    if not armature_obj or armature_obj.type != "ARMATURE":
        return {}

    arm = armature_obj.data
    bone_names = [b.name for b in arm.bones]
    lower_lookup = {b.lower(): b for b in bone_names}
    used: Set[str] = set()
    mapping: Dict[str, str] = {}

    # Pass 1: Exact / case-insensitive / _c / neck_c / head_c matches
    for spec in CT_BONE_SPECS:
        candidates = [spec.name, f"{spec.name}_c"]
        if spec.short_c_name:
            candidates.append(spec.short_c_name)
        for cand in candidates:
            hit = lower_lookup.get(cand.lower())
            if hit and hit not in used:
                mapping[spec.name] = hit
                used.add(hit)
                break

    # Pass 2: Smart Spine Chain mapping (detect 3-spine vs 4-spine rigs!)
    spine_targets = ["spine_0", "spine_1", "spine_2", "spine_3"]
    if not all(s in mapping for s in spine_targets):
        pelvis_name = mapping.get("pelvis")
        if not pelvis_name:
            for b in bone_names:
                if normalize_for_match(b) in _DIRECT_ALIASES["pelvis"] and detect_side(b) == "C":
                    pelvis_name = b
                    mapping["pelvis"] = b
                    used.add(b)
                    break

        # Collect unmapped center torso candidates between pelvis and neck
        neck_name = mapping.get("neck_0")
        if not neck_name:
            for b in bone_names:
                if b not in used and normalize_for_match(b) in _DIRECT_ALIASES["neck_0"] and detect_side(b) == "C":
                    neck_name = b
                    break

        torso_chain: List[str] = []
        if neck_name and neck_name in arm.bones:
            cur = arm.bones[neck_name].parent
            while cur and cur.name != pelvis_name:
                if cur.name not in used and detect_side(cur.name) == "C":
                    torso_chain.append(cur.name)
                cur = cur.parent
            torso_chain.reverse()

        # Filter obvious twist/jiggle bones out of torso chain
        torso_chain = [
            b for b in torso_chain
            if not any(kw in b.lower() for kw in ("twist", "jiggle", "helper", "root", "pelvis", "hip"))
        ]
        if 2 <= len(torso_chain) <= 4:
            for ct_spine, src_spine in zip(spine_targets, torso_chain):
                if ct_spine not in mapping and src_spine not in used:
                    mapping[ct_spine] = src_spine
                    used.add(src_spine)

    # Pass 3: Normalized aliases, twists, and fingers
    for spec in CT_BONE_SPECS:
        if spec.name in mapping:
            continue

        # Finger matching
        if spec.name.startswith("finger_"):
            hit = _match_finger_bone(spec.name, bone_names, used)
            if hit:
                mapping[spec.name] = hit
                used.add(hit)
            continue

        # Twist matching
        if spec.name in _TWIST_ALIASES:
            aliases = _TWIST_ALIASES[spec.name]
            for bname in bone_names:
                if bname in used:
                    continue
                low = bname.lower()
                nrm = normalize_for_match(bname)
                side = detect_side(bname)
                if side != spec.side:
                    continue
                if low in aliases or f"{nrm}_{side.lower()}" in aliases:
                    mapping[spec.name] = bname
                    used.add(bname)
                    break
            continue

        # Direct center aliases
        if spec.name in _DIRECT_ALIASES:
            aliases = _DIRECT_ALIASES[spec.name]
            aliases_compact = {a.replace("_", "") for a in aliases if a.isascii()}
            for bname in bone_names:
                if bname in used:
                    continue
                if spec.side != "C" and detect_side(bname) != spec.side:
                    continue
                nrm = normalize_for_match(bname)
                if (
                    bname.lower() in aliases
                    or nrm in aliases
                    or nrm.replace("_", "") in aliases_compact
                    or bname in aliases
                ):
                    mapping[spec.name] = bname
                    used.add(bname)
                    break
            continue

        # Sided body aliases (clavicle_L -> base 'clavicle' + side 'L')
        if spec.name.endswith(("_L", "_R")):
            base = spec.name[:-2]
            aliases = _SIDED_ALIASES.get(base, (base,))
            aliases_compact = {a.replace("_", "") for a in aliases if a.isascii()}
            for bname in bone_names:
                if bname in used:
                    continue
                if detect_side(bname) != spec.side:
                    continue
                nrm = normalize_for_match(bname)
                # Exclude twist bones from matching main limb bones
                if "twist" in nrm:
                    continue
                if (
                    nrm in aliases
                    or nrm.replace("_", "") in aliases_compact
                    or any(bname == a or bname.endswith(a) for a in aliases if not a.isascii())
                ):
                    mapping[spec.name] = bname
                    used.add(bname)
                    break

    return mapping


def get_final_ct_name(
    ct_name: str,
    use_c_suffix: bool = False,
    c_spine_head: bool = True,
    c_arms: bool = True,
    c_legs: bool = True,
    use_short_neck_head_c: bool = False,
) -> str:
    """Compute final exported CS2 bone name, applying _c appendage options if enabled."""
    if not use_c_suffix:
        return ct_name
    spec = CT_SPEC_BY_NAME.get(ct_name)
    if not spec:
        return ct_name
    if spec.region == "OTHER":
        return ct_name
    if spec.region == "SPINE_HEAD" and not c_spine_head:
        return ct_name
    if spec.region == "ARMS" and not c_arms:
        return ct_name
    if spec.region == "LEGS" and not c_legs:
        return ct_name
    if use_short_neck_head_c and spec.short_c_name:
        return spec.short_c_name
    return f"{ct_name}_c"


def analyze_missing_bones(mappings: List[Tuple[str, str, bool]]) -> List[str]:
    """Analyze unmapped required bones and produce actionable warnings.

    Args:
        mappings: List of (ct_name, source_bone, user_optional).
    """
    warnings: List[str] = []
    mapped_set = {ct for ct, src, _ in mappings if src}
    skipped_set = {ct for ct, src, opt in mappings if opt and not src}

    missing_req = []
    for spec in CT_BONE_SPECS:
        if spec.required and spec.name not in mapped_set and spec.name not in skipped_set:
            missing_req.append(spec.name)

    if "spine_3" in missing_req:
        warnings.append(
            "Missing spine_3: If fused into spine_2, duplicate spine_2 up to chest, "
            "duplicate its vertex group, and split upper/lower weights in Weight Paint so posture isn't rigid."
        )
    if "spine_0" in missing_req:
        warnings.append(
            "Missing spine_0: If fused into pelvis, duplicate pelvis/spine_1 near lower waist "
            "and split its vertex weights so hips bend naturally."
        )

    other_missing = [b for b in missing_req if b not in ("spine_0", "spine_3")]
    if other_missing:
        preview = ", ".join(other_missing[:8])
        more = f" (+{len(other_missing) - 8} more)" if len(other_missing) > 8 else ""
        warnings.append(f"Unmapped required bones ({len(other_missing)}): {preview}{more}")

    return warnings


def find_non_ascii_bones(
    armature_obj,
    mapped_source_bones: Set[str],
) -> List[Tuple[str, str]]:
    """Find unmapped bones containing non-ASCII chars and propose safe ASCII names."""
    if not armature_obj or armature_obj.type != "ARMATURE":
        return []

    existing = {b.name for b in armature_obj.data.bones}
    proposals: List[Tuple[str, str]] = []
    counter = 1

    for bone in armature_obj.data.bones:
        if bone.name in mapped_source_bones:
            continue
        if bone.name.isascii():
            continue

        # Attempt readable transliteration from common CJK tokens
        candidate = bone.name
        side_suffix = ""
        side = detect_side(candidate)
        if side in ("L", "R"):
            side_suffix = f"_{side}"

        for cjk, eng in _CJK_TOKEN_MAP.items():
            candidate = candidate.replace(cjk, f"_{eng}_")

        # Keep only ASCII word chars
        ascii_only = re.sub(r"[^A-Za-z0-9_]+", "_", candidate).strip("_")
        ascii_only = re.sub(r"_+", "_", ascii_only)

        if not ascii_only or ascii_only in ("L", "R"):
            ascii_only = f"extra_bone_{counter:03d}"
            counter += 1
        elif side_suffix and not ascii_only.endswith(side_suffix):
            ascii_only = f"{ascii_only}{side_suffix}"

        # Ensure uniqueness
        base_cand = ascii_only
        idx = 1
        while ascii_only in existing:
            ascii_only = f"{base_cand}_{idx}"
            idx += 1
        existing.add(ascii_only)
        proposals.append((bone.name, ascii_only))

    return proposals
