"""
bootstrap_utils.py — shared package reload utility for all Maya pipeline tools.
"""

import sys
import importlib
import pkgutil


def reload_package(package):
    """Reload a package and all its submodules.

    Args:
        package: An already-imported Python package object.
    """
    for _, mod_name, _ in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        if mod_name in sys.modules:
            importlib.reload(sys.modules[mod_name])


def purge_modules(prefix):
    """Remove all sys.modules entries whose name equals or starts with *prefix*.

    Args:
        prefix (str): Module name or package prefix (e.g. 'rigging_pipeline').
    """
    to_delete = [
        name for name in sys.modules
        if name == prefix or name.startswith(prefix + ".")
    ]
    for name in to_delete:
        del sys.modules[name]
