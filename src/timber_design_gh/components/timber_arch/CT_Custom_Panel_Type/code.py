# r: timber_design>=0.3.1
"""Assembles a Buildup from a layer structure, the agents that build its layers and detail sets."""

import Grasshopper
import System

from timber_design_gh import describe_buildup
from timber_design_gh import error
from timber_design_gh import feature_defaults_by_type
from timber_design_gh import remark
from timber_design_populator import Buildup
from timber_design_populator import save_buildup


class CustomPanelTypeComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(
        self,
        name: str,
        layer_structure,
        agents: System.Collections.Generic.List[object],
        detail_sets: System.Collections.Generic.List[object],
        standard_beam_width: float,
        filepath: str,
        save: bool,
    ):
        if layer_structure is None:
            remark(ghenv.Component, "Give a layer structure (AK: Panel Layer Definition, AK: Subdivide Layer).")
            return None, None
        try:
            panel_type = Buildup(
                name or "custom_buildup",
                getattr(layer_structure, "Value", layer_structure),
                agents=[getattr(a, "Value", a) for a in agents or [] if a is not None],
                default_detail_sets=feature_defaults_by_type(detail_sets),
                standard_beam_width=standard_beam_width,
            )
            if filepath and save:
                save_buildup(panel_type, filepath)
                remark(ghenv.Component, "Saved to {}.".format(filepath))
        except (ValueError, TypeError, IOError, OSError) as e:
            error(ghenv.Component, str(e))
            return None, None
        return panel_type, describe_buildup(panel_type)
