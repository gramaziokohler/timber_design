# r: timber_design>=0.3.1
"""Framing of the stair's landings: perimeter trimmers, joists and deck boards."""

import Grasshopper

from timber_design_gh import error
from timber_design_gh import kwargs_by_input_name
from timber_design_stairs import LandingFrame

NAMES = ["trimmer_width", "trimmer_height", "joist_width", "joist_height", "joist_spacing", "board_width", "deck_thickness", "joist_mill_depth"]


class LandingFrameComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(
        self,
        trimmer_width: float,
        trimmer_height: float,
        joist_width: float,
        joist_height: float,
        joist_spacing: float,
        board_width: float,
        deck_thickness: float,
        joist_mill_depth: float,
    ):
        kwargs = kwargs_by_input_name(ghenv, [trimmer_width, trimmer_height, joist_width, joist_height, joist_spacing, board_width, deck_thickness, joist_mill_depth], NAMES)
        try:
            return LandingFrame(**kwargs)
        except (ValueError, TypeError) as e:
            error(ghenv.Component, str(e))
            return None
