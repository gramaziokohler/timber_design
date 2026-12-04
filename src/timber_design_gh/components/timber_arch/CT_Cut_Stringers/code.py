# r: timber_design>=0.3.1
"""Open (cut) stringers under the treads, with a seat notch for every step."""

import Grasshopper

from timber_design_gh import error
from timber_design_gh import kwargs_by_input_name
from timber_design_stairs import CutStringers

NAMES = ["thickness", "depth", "waist", "count", "inset"]


class CutStringersComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(
        self,
        thickness: float,
        depth: float,
        waist: float,
        count: int,
        inset: float,
    ):
        kwargs = kwargs_by_input_name(ghenv, [thickness, depth, waist, count, inset], NAMES)
        try:
            return CutStringers(**kwargs)
        except (ValueError, TypeError) as e:
            error(ghenv.Component, str(e))
            return None
