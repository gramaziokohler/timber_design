# r: timber_design>=0.3.1
"""Plan layout of a stair: straight, L (quarter landing) or U (half landing)."""

import Grasshopper

from timber_design_gh import error
from timber_design_gh import remark
from timber_design_stairs import LLayout
from timber_design_stairs import StraightLayout
from timber_design_stairs import ULayout


class StairLayoutComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, shape: str, turn: str, split: int, gap: float, landing_depth: float):
        shape = (shape or "straight").strip().lower()
        given = [turn, split, gap, landing_depth]
        turn = (turn or "left").strip().lower()
        try:
            if shape == "straight":
                if any(value is not None for value in given):
                    remark(ghenv.Component, "A straight stair has no landing: turn, split, gap and landing_depth are ignored.")
                return StraightLayout()
            if shape == "l":
                if gap is not None or landing_depth is not None:
                    remark(ghenv.Component, "gap and landing_depth only apply to U layouts and are ignored.")
                return LLayout(turn=turn, split=split)
            if shape == "u":
                return ULayout(turn=turn, split=split, gap=gap, landing_depth=landing_depth)
        except ValueError as e:
            error(ghenv.Component, str(e))
            return None
        error(ghenv.Component, "Unknown shape '{}', choose from: straight, L, U.".format(shape))
        return None
