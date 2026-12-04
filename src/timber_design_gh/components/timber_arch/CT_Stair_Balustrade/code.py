# r: timber_design>=0.3.1
"""Newel posts and handrails on one or both sides of a stair."""

import Grasshopper

from timber_design_gh import error
from timber_design_gh import kwargs_by_input_name
from timber_design_stairs import Balustrade

SIDES = {"both": ("left", "right"), "left": ("left",), "right": ("right",)}
NAMES = ["newel_size", "notch_depth", "newel_overrun", "handrail_width", "handrail_height_section", "handrail_height", "rail_joint"]


class StairBalustradeComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(
        self,
        sides: str,
        newel_size: float,
        notch_depth: float,
        newel_overrun: float,
        handrail_width: float,
        handrail_height_section: float,
        handrail_height: float,
        rail_joint: str,
    ):
        side_names = SIDES.get((sides or "both").strip().lower())
        if side_names is None:
            error(ghenv.Component, "Unknown sides '{}', choose from: {}.".format(sides, ", ".join(SIDES)))
            return None
        args = [sides, newel_size, notch_depth, newel_overrun, handrail_width, handrail_height_section, handrail_height, rail_joint]
        kwargs = kwargs_by_input_name(ghenv, args, NAMES)
        if "rail_joint" in kwargs:
            kwargs["rail_joint"] = kwargs["rail_joint"].strip().lower()
        try:
            return Balustrade(sides=side_names, **kwargs)
        except (ValueError, TypeError) as e:
            error(ghenv.Component, str(e))
            return None
