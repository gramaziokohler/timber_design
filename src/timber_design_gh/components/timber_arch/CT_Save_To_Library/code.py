# r: timber_design>=0.3.1
"""Saves a buildup, detail set, panel joint detail or joint detail rules to a library folder."""

import Grasshopper

from timber_design_gh import component_library
from timber_design_gh import document_path
from timber_design_gh import error
from timber_design_gh import remark
from timber_design_populator import project_library_path


class SaveToLibraryComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, item, name: str, description: str, folder: str, save: bool, overwrite: bool):
        item = getattr(item, "Value", item)
        if item is None:
            remark(ghenv.Component, "Give a buildup, detail set, panel joint detail or joint detail rules.")
            return None
        if not folder:
            path = document_path(ghenv)
            if not path:
                error(ghenv.Component, "Save the .gh file first (to use its project library), or give a folder.")
                return None
            folder = project_library_path(path)
        if not save:
            remark(ghenv.Component, "Set save to write to {}.".format(folder))
            return None
        try:
            return component_library(ghenv).save(item, name=name or None, path=folder.strip(), description=description, overwrite=bool(overwrite))
        except (ValueError, TypeError, IOError, OSError) as e:
            error(ghenv.Component, str(e))
            return None
