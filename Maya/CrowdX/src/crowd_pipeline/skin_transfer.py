"""
Core skin transfer functionality for CrowdX.
Handles transferring skin from source joints to target joints using OpenMaya API 2.0.
Optimized for maximum performance on large meshes and batch operations.
"""

import os
import maya.cmds as cmds
import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
from typing import Dict, List, Optional, Tuple


class SkinTransferError(Exception):
    """Custom exception for skin transfer errors."""
    pass


def _short_name(dag_path: str) -> str:
    """Return the unqualified node name from a DAG path."""
    return dag_path.split("|")[-1].split(":")[-1]


def _detect_influence_prefix(src_joint_names: List[str], influences: List[str]) -> str:
    """
    Detect a common name prefix on skin cluster influences relative to mapping
    source joint names.  E.g. mapping has 'pelvis' but influences have
    'chr_pelvis' → returns 'chr_'.

    Iterates ALL source names (not just the first N), collects candidate prefixes
    per name, stops after accumulating 8 valid prefix-candidate entries, then
    returns the single prefix that is consistent across all of them.
    This ensures face-mesh transfers (where the first N mapping sources are body
    joints absent from the face skin cluster) still detect the prefix via joints
    like 'head' or 'FACIAL_C_FacialRoot' that DO appear in the face cluster.
    Returns '' when none is found or the result is ambiguous.
    """
    influence_shorts = [_short_name(inf) for inf in influences]

    candidates_per_joint = []
    for name in src_joint_names:
        if name in influence_shorts:
            continue  # exact match — no prefix on this joint, keep scanning

        prefixes = set()
        for short in influence_shorts:
            if short.endswith(name) and short != name:
                prefixes.add(short[: -len(name)])

        if prefixes:
            candidates_per_joint.append(prefixes)
            if len(candidates_per_joint) >= 8:
                break  # enough evidence collected

    if not candidates_per_joint:
        return ""

    common = candidates_per_joint[0]
    for s in candidates_per_joint[1:]:
        common = common & s

    return common.pop() if len(common) == 1 else ""


def _resolve_joint(
    name: str,
    influences: List[str],
    dest_namespace: Optional[str] = None,
    use_namespace: bool = False,
    src_prefix: str = "",
) -> Optional[str]:
    """
    Resolve a mapping joint name to a unique DAG path.

    Source joints (rig) match existing skin influences first.
    Destination joints (crowd) prefer the crowd skeleton namespace.
    src_prefix is used as a fallback when source joint names in the mapping
    differ from influence names by a common prefix (e.g. 'pelvis' → 'chr_pelvis').
    """
    if name in influences:
        return name

    if use_namespace and dest_namespace:
        qualified = f"{dest_namespace}:{name}"
        if qualified in influences:
            return qualified

        matches = cmds.ls(qualified, type="joint", long=False) or []
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise SkinTransferError(f"Found >1 matches for '{qualified}'")

    short_matches = [inf for inf in influences if _short_name(inf) == name]
    if len(short_matches) == 1:
        return short_matches[0]
    if len(short_matches) > 1:
        raise SkinTransferError(
            f"Found >1 matches for '{name}' in skin cluster influences"
        )

    if use_namespace and dest_namespace:
        qualified = f"{dest_namespace}:{name}"
        matches = cmds.ls(qualified, type="joint", long=False) or []
        if len(matches) == 1:
            return matches[0]

    matches = cmds.ls(name, type="joint", long=False) or []
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise SkinTransferError(f"Found >1 matches for '{name}'")

    # Prefix fallback: try '{src_prefix}{name}' when influences carry a prefix
    if src_prefix:
        prefixed = f"{src_prefix}{name}"
        if prefixed in influences:
            return prefixed
        p_matches = [inf for inf in influences if _short_name(inf) == prefixed]
        if len(p_matches) == 1:
            return p_matches[0]
        if len(p_matches) > 1:
            raise SkinTransferError(f"Found >1 matches for prefixed joint '{prefixed}'")

    return None


def _build_joint_index(path_list) -> Dict[str, int]:
    """Map influence DAG paths and unique short names to influence indices."""
    joint_to_index: Dict[str, int] = {}
    short_name_hits: Dict[str, List[str]] = {}

    for i, path in enumerate(path_list):
        partial = path.partialPathName()
        short = _short_name(partial)
        joint_to_index[partial] = i
        short_name_hits.setdefault(short, []).append(partial)

    for short, names in short_name_hits.items():
        if len(names) == 1:
            joint_to_index[short] = joint_to_index[names[0]]

    return joint_to_index


def _find_nearest_main_ancestor(
    influence_dag: str, main_joints: set, src_prefix: str = ""
) -> Optional[str]:
    """
    Walk up the node hierarchy for influence_dag and return the plain (un-prefixed)
    short name of the nearest joint ancestor whose name is in main_joints, or None.

    Uses no type filter on listRelatives so that non-joint intermediate nodes
    (transforms, groups) do not silently terminate the traversal.  Only joint-type
    nodes are tested against main_joints; non-joint parents are climbed past.

    When src_prefix is set, also tries stripping it from the parent short name
    so that prefixed scene joints (e.g. 'chr_thigh_l') still match the plain
    mapping key ('thigh_l') stored in main_joints.
    """
    current = influence_dag
    for _ in range(80):
        try:
            parents = cmds.listRelatives(current, parent=True, fullPath=False) or []
        except Exception:
            return None
        if not parents:
            return None
        parent = parents[0]
        # Only test joint-type nodes against main_joints; climb past non-joints
        try:
            is_joint = cmds.nodeType(parent) == "joint"
        except Exception:
            is_joint = False

        if is_joint:
            parent_short = _short_name(parent)
            if parent_short in main_joints:
                return parent_short
            if src_prefix and parent_short.startswith(src_prefix):
                stripped = parent_short[len(src_prefix):]
                if stripped in main_joints:
                    return stripped  # return plain name so src_to_dest lookup works

        current = parent
    return None


class SkinTransfer:
    """Manages skin cluster transfers using OpenMaya API for optimal performance."""

    def __init__(self):
        """Initialize skin transfer manager."""
        self.mapping = {}  # destination_joint -> [source_joints]

    def load_mapping(self, mapping_dict: Dict[str, List[str]]) -> None:
        """
        Load joint mapping dictionary.

        Args:
            mapping_dict: Dictionary with format {dest_joint: [src1, src2, ...]}
        """
        self.mapping = mapping_dict

    def parse_mapping_file(self, file_path: str) -> Dict[str, List[str]]:
        """
        Parse mapping file with format 'SourceJoint=TargetJoint' (one per line).
        Supports multiple sources: 'Source1,Source2,Source3=Target'
        
        Returns reverse mapping: {target: [source1, source2, ...]}

        Args:
            file_path: Path to mapping text file

        Returns:
            Dictionary mapping destination joints to lists of source joints
        """
        if not os.path.exists(file_path):
            raise SkinTransferError(f"Mapping file not found: {file_path}")
        
        mapping = {}
        try:
            with open(file_path, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" not in line:
                        print(f"Skipping invalid line: {line}")
                        continue
                    
                    sources, target = line.split("=", 1)
                    target = target.strip()
                    
                    # Parse multiple sources (comma-separated)
                    source_list = [s.strip() for s in sources.split(",")]
                    source_list = [s for s in source_list if s]
                    
                    if target and source_list:
                        if target not in mapping:
                            mapping[target] = []
                        mapping[target].extend(source_list)
        except IOError as e:
            raise SkinTransferError(f"Failed to read mapping file: {e}")

        return mapping

    def get_mesh_skin_cluster(self, mesh: str) -> str:
        """
        Get skin cluster node for a mesh.

        Args:
            mesh: Name of mesh shape

        Returns:
            Name of skin cluster node
        """
        try:
            # Skip Orig shapes
            if mesh.endswith("Orig"):
                raise SkinTransferError(f"Cannot transfer skin on '{mesh}' (Orig shape)")
            
            # Find skin cluster by checking history for skinCluster node type
            try:
                history = cmds.listHistory(mesh)
                skin_clusters = [node for node in history if cmds.nodeType(node) == "skinCluster"]
            except:
                # Fallback: try alternative method
                skin_clusters = []
                try:
                    # Try to find deformer set connected to mesh
                    shape_list = cmds.ls(mesh, shapes=True)
                    if shape_list:
                        obj = shape_list[0]
                        skinning_list = cmds.listConnections(obj, type="skinCluster")
                        if skinning_list:
                            skin_clusters = skinning_list
                except:
                    pass
            
            if not skin_clusters:
                raise SkinTransferError(
                    f"Mesh '{mesh}' has no skin cluster. Please ensure it's properly skinned."
                )
            return skin_clusters[0]
        except SkinTransferError:
            raise
        except Exception as e:
            raise SkinTransferError(f"Error getting skin cluster for {mesh}: {e}")

    def _build_extended_mapping(
        self,
        weighted_joints: List[str],
        src_prefix: str = "",
        dest_namespace: Optional[str] = None,
    ) -> Dict[str, List[str]]:
        """
        Extend the base mapping so that every influence in the skin cluster that
        is NOT explicitly listed is routed to the correct destination.

        Strategy — two passes:

        1. TOP-DOWN (primary): for each explicitly-mapped source joint, call
           listRelatives(allDescendants=True) to collect ALL descendant joints in
           one shot.  Every descendant that is an actual influence on this mesh
           and has no explicit mapping of its own is routed to the same
           destination as its mapped ancestor.  This handles the entire
           MetaHuman facial hierarchy (tongue chains, brow chains, etc.) without
           level-by-level traversal.

        2. BOTTOM-UP fallback: any influence still unmapped after pass 1
           (e.g. a joint that somehow ended up outside a mapped subtree) is
           walked up with _find_nearest_main_ancestor as a safety net.

        src_prefix is used to normalise prefixed influence names (e.g.
        'chr_pelvis') back to plain mapping keys ('pelvis') throughout.

        dest_namespace: when provided, crowd-skeleton joints in that namespace
        are excluded from the source short-name map.  This is critical when the
        scene was saved after a previous transfer — the skin cluster already
        contains crowd joints, and without exclusion the short-name lookup could
        resolve a source name (e.g. 'head') to the crowd joint instead of the
        MetaHuman joint, causing listRelatives to walk the crowd hierarchy and
        find no facial descendants.
        """
        src_to_dest: Dict[str, str] = {}
        for dest, srcs in self.mapping.items():
            for src in srcs:
                src_to_dest[src.strip()] = dest

        main_joints = set(src_to_dest.keys())

        extended: Dict[str, List[str]] = {
            dest: list(srcs) for dest, srcs in self.mapping.items()
        }

        # Fast lookup: short name → full influence name.
        # Crowd-namespace joints are excluded so that source names (e.g. 'head')
        # always resolve to the MetaHuman joint, not to a crowd joint that
        # happens to share the same short name after namespace stripping.
        ns_prefix = f"{dest_namespace}:" if dest_namespace else None
        weighted_short_map: Dict[str, str] = {}
        for w in weighted_joints:
            if ns_prefix and w.startswith(ns_prefix):
                continue  # skip crowd skeleton joints
            s = _short_name(w)
            if s not in weighted_short_map:
                weighted_short_map[s] = w

        auto_added: List[str] = []

        # ── Pass 1: top-down descendant collection ────────────────────────────
        for src_plain, dest in src_to_dest.items():
            # Resolve the actual scene name of this source joint
            actual = None
            if src_plain in weighted_short_map:
                actual = weighted_short_map[src_plain]
            elif src_prefix:
                prefixed = f"{src_prefix}{src_plain}"
                if prefixed in weighted_short_map:
                    actual = weighted_short_map[prefixed]

            if actual is None:
                continue  # this source joint is not an influence on this mesh

            try:
                descendants = (
                    cmds.listRelatives(
                        actual, allDescendants=True, type="joint", fullPath=False
                    )
                    or []
                )
            except Exception:
                descendants = []

            for desc in descendants:
                desc_short = _short_name(desc)
                desc_norm = (
                    desc_short[len(src_prefix):]
                    if src_prefix and desc_short.startswith(src_prefix)
                    else desc_short
                )
                if desc_norm in main_joints or desc_short in main_joints:
                    continue  # has its own explicit mapping
                if desc_short not in weighted_short_map:
                    continue  # not an influence on this mesh
                if desc_short not in extended[dest]:
                    extended[dest].append(desc_short)
                    auto_added.append(f"  auto: {desc_short} -> {dest} (descendant of {src_plain})")

        # ── Pass 2: bottom-up fallback for any remaining unmapped influences ──
        mapped_srcs: set = {s for srcs in extended.values() for s in srcs}
        for influence in weighted_joints:
            short = _short_name(influence)
            normalized = (
                short[len(src_prefix):]
                if src_prefix and short.startswith(src_prefix)
                else short
            )
            if normalized in main_joints or short in main_joints:
                continue
            if short in mapped_srcs:
                continue  # already handled in pass 1
            ancestor = _find_nearest_main_ancestor(influence, main_joints, src_prefix)
            if ancestor is None:
                continue
            dest = src_to_dest[ancestor]
            if short not in extended[dest]:
                extended[dest].append(short)
                mapped_srcs.add(short)
                auto_added.append(f"  auto (fallback): {short} -> {dest} (ancestor: {ancestor})")

        if auto_added:
            print(f"Auto-redistributing {len(auto_added)} unmapped joint(s):")
            for msg in auto_added:
                print(msg)

        return extended

    def transfer_skin(
        self,
        mesh: str,
        verbose: bool = True,
        dest_namespace: Optional[str] = None,
    ) -> Tuple[int, int]:
        """
        Transfer skin weights using OpenMaya API for optimal performance.
        Processes all weights in memory and writes back in one operation.

        Returns:
            Tuple of (successful_transfers, failed_transfers)
        """
        if not self.mapping:
            raise SkinTransferError("No mapping loaded")

        try:
            skin_cluster = self.get_mesh_skin_cluster(mesh)
        except SkinTransferError:
            raise

        cmds.refresh(suspend=True)
        cmds.undoInfo(openChunk=True)

        try:
            # ── Phase 1: cmds-only — build mapping and add crowd influences ──────

            weighted_joints = cmds.skinCluster(skin_cluster, q=True, influence=True) or []
            print(f"  [{mesh}] Skin cluster: {skin_cluster}, influences: {len(weighted_joints)}")

            all_src_joints = [s.strip() for srcs in self.mapping.values() for s in srcs]
            src_prefix = _detect_influence_prefix(all_src_joints, weighted_joints)
            if src_prefix:
                print(f"  Detected source prefix: '{src_prefix}'")

            effective_mapping = self._build_extended_mapping(
                weighted_joints, src_prefix, dest_namespace=dest_namespace
            )

            # Add any crowd destination joints that are not yet influences
            crowd_joints_missing = []
            crowd_joints_added = 0
            for dest in self.mapping.keys():
                resolved_dest = _resolve_joint(
                    dest, weighted_joints, dest_namespace, use_namespace=True
                )
                if not resolved_dest:
                    crowd_joints_missing.append(dest)
                    continue
                if resolved_dest not in weighted_joints:
                    try:
                        cmds.skinCluster(
                            skin_cluster, edit=True,
                            addInfluence=resolved_dest, weight=0.0,
                        )
                        crowd_joints_added += 1
                    except Exception as add_err:
                        print(f"  Warning: could not add influence '{resolved_dest}': {add_err}")

            if crowd_joints_missing:
                print(
                    f"  WARNING: {len(crowd_joints_missing)} crowd joint(s) not found in scene: "
                    + str(crowd_joints_missing[:5])
                    + (" ..." if len(crowd_joints_missing) > 5 else "")
                )
                print("  TIP: Run 'Skeleton Snap' first to import the crowd skeleton.")
            if crowd_joints_added:
                print(f"  Added {crowd_joints_added} crowd joint(s) to skin cluster")

            # Refresh influence list after structural changes
            weighted_joints = cmds.skinCluster(skin_cluster, q=True, influence=True) or []

            # ── Phase 2: fresh OpenMaya objects (after all addInfluence calls) ───
            sel_list = om.MSelectionList()
            sel_list.add(skin_cluster)
            skin_fn = oma.MFnSkinCluster(sel_list.getDependNode(0))

            path_list = skin_fn.influenceObjects()
            joint_to_index = _build_joint_index(path_list)

            geom_path = skin_fn.getPathAtIndex(0)
            vtx_count = om.MItGeometry(geom_path).count()

            comp_fn = om.MFnSingleIndexedComponent()
            vtx_components = comp_fn.create(om.MFn.kMeshVertComponent)
            comp_fn.addElements(list(range(vtx_count)))

            weights, num_influences = skin_fn.getWeights(geom_path, vtx_components)

            # ── Pre-flight: detect already-zeroed MetaHuman weights ───────────────
            # Sample a few source joints; if their total weight across all vertices
            # is near zero, the transfer was already performed (saved scene re-open).
            sample_src_indices = []
            for src_plain in all_src_joints[:10]:
                for candidate in (src_plain, f"{src_prefix}{src_plain}" if src_prefix else None):
                    if candidate is None:
                        continue
                    key = candidate if candidate in joint_to_index else None
                    if key is None:
                        short = _short_name(candidate)
                        if short in joint_to_index:
                            key = short
                    if key is not None:
                        sample_src_indices.append(joint_to_index[key])
                        break
                if len(sample_src_indices) >= 5:
                    break

            if sample_src_indices:
                sample_total = sum(
                    weights[v * num_influences + idx]
                    for v in range(vtx_count)
                    for idx in sample_src_indices
                )
                # Threshold: less than 0.5 total weight across the sample joints
                if sample_total < 0.5:
                    print(
                        f"  WARNING: Source MetaHuman joints have near-zero total weight "
                        f"({sample_total:.4f}). "
                        "Transfer was likely already performed in a previous session. "
                        "The crowd joints already hold the skin weights."
                    )
                    return 0, 0

            # ── Phase 3: accumulate weights in memory ─────────────────────────────
            successful = 0
            failed = 0
            transferred_any = False

            for dest_joint, src_joints in effective_mapping.items():
                resolved_dest = _resolve_joint(
                    dest_joint, weighted_joints, dest_namespace, use_namespace=True
                )
                if not resolved_dest:
                    if verbose:
                        print(f"  SKIP dest '{dest_joint}' — not found in scene")
                    failed += 1
                    continue

                dest_key = resolved_dest
                if dest_key not in joint_to_index:
                    dest_key = _short_name(resolved_dest)
                if dest_key not in joint_to_index:
                    print(f"  SKIP dest '{resolved_dest}' — not in skin cluster index")
                    failed += 1
                    continue

                dest_index = joint_to_index[dest_key]

                valid_src_indices = []
                for src in src_joints:
                    resolved_src = _resolve_joint(
                        src, weighted_joints, dest_namespace,
                        use_namespace=False, src_prefix=src_prefix,
                    )
                    if not resolved_src:
                        failed += 1
                        continue

                    src_key = resolved_src
                    if src_key not in joint_to_index:
                        src_key = _short_name(resolved_src)
                    if src_key in joint_to_index:
                        valid_src_indices.append(joint_to_index[src_key])
                    else:
                        print(f"  SKIP src '{resolved_src}' — not in skin cluster index")
                        failed += 1

                if not valid_src_indices:
                    failed += 1
                    continue

                for vtx_idx in range(vtx_count):
                    base_idx = vtx_idx * num_influences
                    dest_weight_idx = base_idx + dest_index
                    for src_idx in valid_src_indices:
                        src_weight_idx = base_idx + src_idx
                        weights[dest_weight_idx] += weights[src_weight_idx]
                        weights[src_weight_idx] = 0.0

                transferred_any = True
                if verbose:
                    label = ", ".join(src_joints[:3])
                    if len(src_joints) > 3:
                        label += f" (+{len(src_joints) - 3} more)"
                    print(f"  OK: {label} -> {resolved_dest}")
                successful += 1

            if transferred_any:
                influence_indices = om.MIntArray()
                for i in range(num_influences):
                    influence_indices.append(i)
                skin_fn.setWeights(
                    geom_path, vtx_components, influence_indices, weights, normalize=True
                )
            elif not crowd_joints_missing:
                print(f"  No weights moved for '{mesh}' — nothing to transfer")

            return successful, failed

        except Exception as e:
            import traceback as _tb
            print(f"  ERROR in transfer_skin: {e}")
            print(_tb.format_exc())
            raise SkinTransferError(f"Transfer failed: {e}")
        finally:
            cmds.undoInfo(closeChunk=True)
            cmds.refresh(suspend=False)

    def transfer_multiple_meshes(
        self,
        meshes: List[str],
        verbose: bool = True,
        dest_namespace: Optional[str] = None,
    ) -> Dict[str, Tuple[int, int]]:
        """
        Transfer skin on multiple meshes with optimized batching.

        Args:
            meshes: List of mesh names
            verbose: Print transfer information

        Returns:
            Dictionary mapping mesh names to (successful, failed) tuples
        """
        # Global optimization: suspend viewport for all transfers
        cmds.refresh(suspend=True)

        try:
            results = {}
            for mesh in meshes:
                try:
                    successful, failed = self.transfer_skin(
                        mesh, verbose=False, dest_namespace=dest_namespace
                    )
                    results[mesh] = (successful, failed)
                    if verbose:
                        s_str = "✓" if successful > 0 else "✗"
                        print(f"{s_str} {mesh}: {successful} successful, {failed} failed")
                except SkinTransferError as e:
                    print(f"Skipping mesh '{mesh}': {e}")
                    results[mesh] = (0, len(self.mapping))

            return results
        finally:
            # Restore viewport
            cmds.refresh(suspend=False)

    def transfer_skin_with_normalization(
        self,
        mesh: str,
        verbose: bool = True,
        dest_namespace: Optional[str] = None,
    ) -> Tuple[int, int]:
        """Transfer skin (normalization is handled automatically by OpenMaya API)."""
        return self.transfer_skin(mesh, verbose, dest_namespace=dest_namespace)

    def remove_zero_weight_influences(
        self,
        mesh: str,
        threshold: float = 1e-4,
    ) -> List[str]:
        """
        Remove all influences whose total weight across all vertices is below
        threshold from the mesh's skin cluster.  Returns list of removed joint names.
        """
        skin_cluster = self.get_mesh_skin_cluster(mesh)

        sel_list = om.MSelectionList()
        sel_list.add(skin_cluster)
        skin_fn = oma.MFnSkinCluster(sel_list.getDependNode(0))

        geom_path = skin_fn.getPathAtIndex(0)
        vtx_count = om.MItGeometry(geom_path).count()

        comp_fn = om.MFnSingleIndexedComponent()
        vtx_components = comp_fn.create(om.MFn.kMeshVertComponent)
        comp_fn.addElements(list(range(vtx_count)))

        weights, num_influences = skin_fn.getWeights(geom_path, vtx_components)

        # Sum weights per influence across all vertices
        totals = [0.0] * num_influences
        for v in range(vtx_count):
            base = v * num_influences
            for i in range(num_influences):
                totals[i] += weights[base + i]

        path_list = skin_fn.influenceObjects()
        joint_to_index = _build_joint_index(path_list)

        influences = cmds.skinCluster(skin_cluster, q=True, influence=True) or []
        to_remove = []
        for inf in influences:
            short = _short_name(inf)
            idx = joint_to_index.get(inf, joint_to_index.get(short))
            if idx is not None and totals[idx] < threshold:
                to_remove.append(inf)

        cmds.undoInfo(openChunk=True)
        try:
            for inf in to_remove:
                cmds.skinCluster(skin_cluster, e=True, removeInfluence=inf)
        finally:
            cmds.undoInfo(closeChunk=True)

        return to_remove
