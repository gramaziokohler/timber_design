# r: timber_design>=0.3.1
"""A single central cut stringer under the middle of the treads."""

import Grasshopper

from timber_design_gh import error
from timber_design_gh import kwargs_by_input_name
from timber_design_stairs import MonoStringer

NAMES = ["thickness", "depth", "waist"]


class MonoStringerComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(
        self,
        thickness: float,
        depth: float,
        waist: float,
    ):
        kwargs = kwargs_by_input_name(ghenv, [thickness, depth, waist], NAMES)
        try:
            return MonoStringer(**kwargs)
        except (ValueError, TypeError) as e:
            error(ghenv.Component, str(e))
            return None
