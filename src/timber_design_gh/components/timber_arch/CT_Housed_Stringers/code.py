# r: timber_design>=0.3.1
"""Two closed stringers outside the clear width; treads and risers are housed into them."""

import Grasshopper

from timber_design_gh import error
from timber_design_gh import kwargs_by_input_name
from timber_design_stairs import HousedStringers

NAMES = ["thickness", "depth", "housing_depth", "margin_above", "margin_below", "end_margin"]


class HousedStringersComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(
        self,
        thickness: float,
        depth: float,
        housing_depth: float,
        margin_above: float,
        margin_below: float,
        end_margin: float,
    ):
        kwargs = kwargs_by_input_name(ghenv, [thickness, depth, housing_depth, margin_above, margin_below, end_margin], NAMES)
        try:
            return HousedStringers(**kwargs)
        except (ValueError, TypeError) as e:
            error(ghenv.Component, str(e))
            return None
