# r: timber_design>=0.3.1
"""Populates a Model whose panels name their buildups (e.g. from Revit), resolving the names in the library."""

import Grasshopper

from timber_design_gh import component_library
from timber_design_gh import warning
from timber_design_populator import populate_model
from timber_design_populator import populators_for_model


class PopulateFromLibraryComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, Model, library, joint_rules: str, default_buildup):
        if Model is None:
            return None, None, None
        library = component_library(ghenv, library)
        default_buildup = getattr(default_buildup, "Value", default_buildup) or None
        populators, messages = populators_for_model(Model, library=library, default=default_buildup)
        for message in messages:
            warning(ghenv.Component, message)
        model, debug_info = populate_model(Model, populators, library=library, joint_rules=joint_rules or None)
        return model, debug_info, messages
