# r: timber_design>=0.3.1
"""Populates an existing Model with panel framing elements."""

import Grasshopper
import System

from timber_design_populator import populate_model


class PopulateModel(Grasshopper.Kernel.GH_ScriptInstance):
    @property
    def component(self):
        return ghenv.Component  # type: ignore

    def RunScript(self, Model, Populators: System.Collections.Generic.List[object]):
        if not Populators or Model is None:
            return Model, None
        # Copies the model, binds each populator to the copy's panel (it gives the panel its panel
        # type's layers), re-runs the joints (their extensions, interfaces and cuts are not
        # serialized), resolves each joint's detail from the panel types, and populates.
        return populate_model(Model, list(Populators))
