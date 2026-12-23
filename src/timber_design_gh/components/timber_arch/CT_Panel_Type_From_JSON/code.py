# r: timber_design>=0.3.1
"""Reads a Buildup from a JSON file, or a library buildup by name."""

import os

import Grasshopper

from timber_design_gh import component_library
from timber_design_gh import describe_buildup
from timber_design_gh import error
from timber_design_gh import remark
from timber_design_populator import load_buildup


class PanelTypeFromJSONComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, filepath: str):
        library = component_library(ghenv)
        available = library.names("buildup")
        if not filepath:
            remark(ghenv.Component, "Give a JSON file, or a library buildup: {}.".format(", ".join(available)))
            return None, None, available
        filepath = filepath.strip()
        try:
            if os.path.isfile(filepath):
                buildup = load_buildup(filepath)
            else:
                buildup = library.get(filepath, "buildup")
        except (ValueError, TypeError, KeyError, IOError, OSError) as e:
            error(ghenv.Component, "{} (library buildups: {})".format(e, ", ".join(available)))
            return None, None, available
        return buildup, describe_buildup(buildup), available
