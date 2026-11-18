mcCommandsList = {
    "trailingNumbers": {
        'label': 'Trailing Numbers',
        'category': 'naming',
        'description': 'Checks for objects with trailing numbers in their names (e.g., "object1", "mesh_02"). These should be removed for cleaner naming conventions.',
    },
    "duplicatedNames": {
        'label': 'Duplicated Names',
        'category': 'naming',
        'description': 'Detects objects with identical names in the scene. Maya requires unique names, so duplicates can cause issues.',
    },
    "shapeNames":{
        'label': 'Shape Names',
        'category': 'naming',
        'description': 'Validates that shape nodes follow proper naming conventions (should match their transform parent with "Shape" suffix).',
    },
    "namespaces": {
        'label': 'Namespaces',
        'category': 'naming',
        'description': 'Checks for custom namespaces in the scene. Namespaces should be cleaned up before final delivery.',
    },
    "pastedNames": {
        'label': 'Pasted Names',
        'category': 'naming',
        'description': 'Detects objects with "pasted__" prefix, which indicates objects were pasted and may need renaming.',
    },
    "layers": {
        'label': 'Layers',
        'category': 'general',
        'description': 'Checks for display layers in the scene. Display layers should be removed before final delivery.',
    },
    "history": {
        'label': 'History',
        'category': 'general',
        'description': 'Detects construction history on geometry. History should be deleted to keep scenes clean and reduce file size.',
    },
    "shaders": {
        'label': 'Shaders',
        'category': 'general',
        'description': 'Checks for shader assignments and ensures materials are properly assigned to geometry.',
    },
    "unfrozenTransforms": {
        'label': 'Unfrozen Transforms',
        'category': 'general',
        'description': 'Finds objects with non-zero transform values that haven\'t been frozen. Transforms should be frozen at origin for clean models.',
    },
    "uncenteredPivots": {
        'label': 'Uncentered Pivots',
        'category': 'general',
        'description': 'Detects objects where the pivot point is not at the origin (0,0,0). Pivots should be centered for proper transformations.',
    },
    "parentGeometry": {
        'label': 'Parent Geometry',
        'category': 'general',
        'description': 'Checks for geometry objects that are parented to other geometry. This can cause issues in rigging and animation.',
    },
    "emptyGroups": {
        'label': 'Empty Groups',
        'category': 'general',
        'description': 'Finds empty group nodes (transforms with no children). Empty groups should be removed to keep the scene clean.',
    },
    "triangles": {
        'label': 'Triangles',
        'category': 'topology',
        'description': 'Detects triangular faces in the mesh. While triangles are acceptable, quads are preferred for better deformation.',
    },
    "ngons": {
        'label': 'Ngons',
        'category': 'topology',
        'description': 'Finds faces with more than 4 sides (ngons). Ngons can cause shading and deformation issues and should be converted to quads.',
    },
    "openEdges": {
        'label': 'Open Edges',
        'category': 'topology',
        'description': 'Detects edges that belong to only one face, indicating holes or non-manifold geometry. All edges should be shared by exactly two faces.',
    },
    "poles":{
        'label': 'Poles',
        'category': 'topology',
        'description': 'Finds vertices where more or fewer than 4 edges meet. Poles can cause deformation issues and should be minimized.',
    },
    "hardEdges": {
        'label': 'Hard Edges',
        'category': 'topology',
        'description': 'Detects hard edges in the mesh. Hard edges create visible seams and should be used intentionally for creases.',
    },
    "lamina": {
        'label': 'Lamina',
        'category': 'topology',
        'description': 'Finds lamina faces (faces that share all edges). These are duplicate faces that should be removed.',
    },
    "zeroAreaFaces":{
        'label': 'Zero Area Faces',
        'category': 'topology',
        'description': 'Detects faces with zero surface area. These degenerate faces should be removed as they cause rendering issues.',
    },
    "zeroLengthEdges":{
        'label': 'Zero Length Edges',
        'category': 'topology',
        'description': 'Finds edges with zero length (collapsed edges). These should be removed to clean up topology.',
    },
    "noneManifoldEdges":{
        'label': 'None Manifold Edges',
        'category': 'topology',
        'description': 'Detects edges shared by more than two faces. Non-manifold geometry can cause issues in rendering and simulation.',
    },
    "starlike": {
        'label': 'Starlike',
        'category': 'topology',
        'description': 'Finds starlike vertices where edges form a star pattern. These can cause deformation issues and should be avoided.',
    },
    "selfPenetratingUVs":{
        'label': 'Self Penetrating UVs',
        'category': 'UVs',
        'description': 'Detects UV shells that overlap with themselves. Overlapping UVs cause texture bleeding and should be fixed.',
    },
    "missingUVs":{
        'label': 'Missing UVs',
        'category': 'UVs',
        'description': 'Finds geometry without UV coordinates. All geometry must have UVs for proper texturing.',
    },
    "uvRange":{
        'label': 'UV Range',
        'category': 'UVs',
        'description': 'Checks if UV coordinates are outside the 0-1 range. UVs should typically stay within 0-1 for proper texture mapping.',
    },
    "crossBorder":{
        'label': 'Cross Border',
        'category': 'UVs',
        'description': 'Detects UV shells that cross the 0-1 border. This can cause texture seams and should be avoided.',
    },
    "onBorder": {
        'label': 'On Border',
        'category': 'UVs',
        'description': 'Finds UVs that lie exactly on the 0-1 border. These should be slightly offset to prevent texture bleeding.',
    }
}
