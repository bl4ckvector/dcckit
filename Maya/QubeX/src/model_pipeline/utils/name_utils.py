import maya.cmds as cmds

def fix_duplicates():
    """Find duplicate short names and rename with incremental suffix."""
    objs = cmds.ls(long=True)
    names = {}
    for o in objs:
        short = o.split('|')[-1]
        names.setdefault(short, []).append(o)
    for short, paths in names.items():
        if len(paths) > 1:
            for i, path in enumerate(paths, start=1):
                new_name = f"{short}_{i}"
                try: cmds.rename(path, new_name)
                except: cmds.warning(f"Dup fix failed: {path}")
    #self.populate_object_list()
    cmds.inViewMessage(statusMessage="Duplicates fixed",fade=True)

def fix_shape_names():
    """Ensure shape nodes follow transform name conventions."""
    transforms = cmds.ls(type='transform', long=True)
    for t in transforms:
        shapes = cmds.listRelatives(t, shapes=True, fullPath=True) or []
        for s in shapes:
            short_s = s.split('|')[-1]
            correct = t.split('|')[-1] + 'Shape'
            if short_s != correct:
                new = f"{correct}"
                try: cmds.rename(s, new)
                except: cmds.warning(f"Shape rename failed: {s}")
    cmds.inViewMessage(statusMessage="Shape names fixed",fade=True)

def apply_affix(items, affix, mode='prefix'):
    """Adds a prefix or suffix to a list of items."""
    for o in items:
        name = o.split('|')[-1]
        new = (affix + name) if mode == 'prefix' else (name + affix)
        try:
            cmds.rename(o, new)
        except:
            cmds.warning(f"Could not rename {o}")

def search_replace(items, search_text, replace_text):
    """Performs search and replace on the names of items."""
    if not search_text:
        cmds.warning("Enter search text.")
        return
    for o in items:
        name = o.split('|')[-1]
        new = name.replace(search_text, replace_text)
        try:
            cmds.rename(o, new)
        except:
            cmds.warning(f"Could not rename {o}")

def change_case(items, method):
    """Changes the case of item names."""
    for o in items:
        name = o.split('|')[-1]
        if method == 'lower':
            new = name.lower()
        elif method == 'upper':
            new = name.upper()
        elif method == 'title':
            new = name.title()
        elif method == 'camel':
            new = to_camel_case(name)
        else:
            new = name.capitalize()
        try:
            cmds.rename(o, new)
        except:
            cmds.warning(f"Could not rename {o}")

def to_camel_case(text):
    """Convert text to camelCase."""
    if not text:
        return text

    # Split on common separators and spaces
    import re
    words = re.split(r'[_\-\s]+', text)

    # Filter out empty strings
    words = [word for word in words if word]

    if not words:
        return text

    # First word lowercase, rest are title case
    camel_words = [words[0].lower()]
    for word in words[1:]:
        camel_words.append(word.capitalize())

    return ''.join(camel_words)


def get_material_ids_from_selection():
    """Return list of (shading_engine, shader) tuples for materials on selected meshes.

    Excludes the default initialShadingGroup.
    """
    shapes = []
    for xf in cmds.ls(selection=True, long=True) or []:
        shapes += cmds.listRelatives(xf, shapes=True, fullPath=True, noIntermediate=True) or []

    seen = set()
    result = []
    for shape in shapes:
        for sg in cmds.listConnections(shape, type='shadingEngine') or []:
            if sg in seen or sg == 'initialShadingGroup':
                continue
            seen.add(sg)
            shaders = cmds.listConnections(f'{sg}.surfaceShader') or []
            result.append((sg, shaders[0] if shaders else None))
    return result


def _set_material_id_attr(node: str, material_id: str) -> None:
    """Tag a node with a materialId string attribute for USD carry-through."""
    if not cmds.attributeQuery("materialId", node=node, exists=True):
        cmds.addAttr(node, longName="materialId", dataType="string", keyable=False)
    cmds.setAttr(f"{node}.materialId", material_id, type="string")


def _set_purpose_attr(node: str, purpose: str) -> None:
    """Tag a node with a purpose string attribute (render/proxy) for USD carry-through."""
    if not cmds.attributeQuery("purpose", node=node, exists=True):
        cmds.addAttr(node, longName="purpose", dataType="string", keyable=False)
    cmds.setAttr(f"{node}.purpose", purpose, type="string")


def build_material_id_name(base_name: str, material_id: str, purpose: str, suffix: str,
                           instance_number=None, instance_padding=2) -> str:
    """Build a pipeline-convention name from a base name.

    render: {base_name}_{material_id}_{suffix}  e.g. charZebuHumanA_IDskin_GEO
    proxy:  {base_name}_{suffix}                e.g. charZebuHumanA_GEO
    base_name may be a DAG path — only the short name is used.

    When instance_number is provided, it is added to the base name as a
    zero-padded number, before the material ID and suffix.
    """
    base = base_name.split('|')[-1].strip()
    if instance_number is not None:
        base = f"{base}{str(instance_number).zfill(instance_padding)}"
    if purpose == "proxy":
        return f"{base}_{suffix}"
    return f"{base}_{material_id}_{suffix}"


def rename_node_with_material_id(node: str, base_name: str, material_id: str,
                                 purpose: str, suffix: str, instance_number=None,
                                 instance_padding=2) -> str:
    """Rename an existing node to the pipeline convention using base_name.

    materialId and purpose are always stored as string attributes for USD carry-through.
    Returns the new name, or '' if the rename failed.
    """
    base = base_name.split('|')[-1].strip()
    if not base:
        cmds.warning(f"No base name given for '{node}'")
        return ""
    new_name = build_material_id_name(
        base, material_id, purpose, suffix, instance_number, instance_padding)
    try:
        actual = cmds.rename(node, new_name)
    except Exception:
        cmds.warning(f"Could not rename {node}")
        return ""
    _set_material_id_attr(actual, material_id)
    _set_purpose_attr(actual, purpose)
    return actual


def rename_with_material_id(object_name: str, material_id: str, purpose: str, suffix: str) -> list:
    """Rename object(s) matching object_name using the pipeline naming convention.

    object_name may be a short name or a DAG path; the new name is always built
    from the short name so paths never leak into node names.
    Returns list of new names applied.
    """
    # Find the specific object (handle short names or full paths)
    try:
        obj_list = cmds.ls(object_name, long=True) or []
    except Exception:
        obj_list = []

    if not obj_list:
        cmds.warning(f"Object '{object_name}' not found")
        return []

    renamed = []
    # Deepest-first so renaming a parent never invalidates a child path
    for obj in sorted(obj_list, key=lambda p: p.count('|'), reverse=True):
        actual = rename_node_with_material_id(obj, object_name, material_id, purpose, suffix)
        if actual:
            renamed.append(actual)
    return renamed


def rename_material_ids(prefix: str):
    """Rename shading groups and shaders on selected meshes.

    Convention: {prefix}_mat01_SG / {prefix}_mat01_MAT
    Returns list of (old_name, new_name) tuples for shading groups.
    """
    pairs = get_material_ids_from_selection()
    renamed = []
    for idx, (sg, shader) in enumerate(pairs, start=1):
        suffix = f"{idx:02d}"
        new_sg  = f"{prefix}_mat{suffix}_SG"
        new_mat = f"{prefix}_mat{suffix}_MAT"
        try:
            cmds.rename(sg, new_sg)
            renamed.append((sg, new_sg))
        except Exception:
            cmds.warning(f"Could not rename shading group: {sg}")
        if shader:
            try:
                cmds.rename(shader, new_mat)
            except Exception:
                cmds.warning(f"Could not rename shader: {shader}")
    return renamed


#: Asset type prefixes production asset names start with (charScorpion,
#: propJug, envColosseum ...). Stripping one leaves the bare name that the
#: model group under `geo` is built from.
ASSET_TYPE_PREFIXES = ("char", "prop", "vhcl", "bldg", "crowd", "env", "set", "fx")


def strip_asset_type_prefix(asset_name: str) -> str:
    """charScorpion -> Scorpion. Returns the name unchanged if no prefix matches.

    Also returns it unchanged when stripping would leave a name starting with a
    digit (env5140), which Maya cannot use as a node name.
    """
    name = (asset_name or "").strip()
    for prefix in ASSET_TYPE_PREFIXES:
        if name.lower().startswith(prefix) and len(name) > len(prefix):
            rest = name[len(prefix):]
            return name if rest[0].isdigit() else rest
    return name


def suggest_model_variant(asset_name: str, letter: str = "A") -> str:
    """Suggest the model group name that sits under `geo` for an asset.

    The group under `geo` is artist-named and is NOT the pipeline variant
    (AvA/AvB) - production holds both charScorpion -> scorpionA and
    charZebuHuman -> zebuHumanMaleA. The job context therefore cannot supply
    it. This returns the conventional starting point, which the artist edits
    when a model needs a more specific name.

    Returns '' for an empty asset name so the caller can leave the field blank.
    """
    rest = strip_asset_type_prefix(asset_name)
    if not rest:
        return ""
    return f"{rest[0].lower()}{rest[1:]}{letter}"
