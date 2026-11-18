"""Single source of truth for the Plinth version.

Mirror any bump here in PIPELINETOOLS/version_manifest.json and CHANGELOG.md.
"""

VERSION = (0, 1, 0)
__version__ = ".".join(str(part) for part in VERSION)
