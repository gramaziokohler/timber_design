# r: timber_design>=0.3.1
"""Geometric stair rules: a preset with any value overridden."""

import Grasshopper

from timber_design_gh import error
from timber_design_gh import kwargs_by_input_name
from timber_design_stairs import StairRules

PRESETS = {"generic": StairRules.generic, "residential": StairRules.residential, "public": StairRules.public}
RULE_NAMES = [
    "riser_min",
    "riser_max",
    "riser_target",
    "going_min",
    "going_max",
    "step_length_min",
    "step_length_max",
    "step_length_target",
    "max_risers_per_flight",
    "min_clear_width",
    "handrail_height_min",
    "handrail_height_max",
    "max_open_riser_gap",
    "min_nosing_open_riser",
    "landing_min_length",
]


class StairRulesComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(
        self,
        preset: str,
        riser_min: float,
        riser_max: float,
        riser_target: float,
        going_min: float,
        going_max: float,
        step_length_min: float,
        step_length_max: float,
        step_length_target: float,
        max_risers_per_flight: int,
        min_clear_width: float,
        handrail_height_min: float,
        handrail_height_max: float,
        max_open_riser_gap: float,
        min_nosing_open_riser: float,
        landing_min_length: float,
    ):
        args = [
            preset,
            riser_min,
            riser_max,
            riser_target,
            going_min,
            going_max,
            step_length_min,
            step_length_max,
            step_length_target,
            max_risers_per_flight,
            min_clear_width,
            handrail_height_min,
            handrail_height_max,
            max_open_riser_gap,
            min_nosing_open_riser,
            landing_min_length,
        ]
        preset = (preset or "generic").strip().lower()
        factory = PRESETS.get(preset)
        if factory is None:
            error(ghenv.Component, "Unknown preset '{}', choose from: {}.".format(preset, ", ".join(PRESETS)))
            return None, None
        rules = factory(**kwargs_by_input_name(ghenv, args, RULE_NAMES))
        info = "\n".join(["preset: {}".format(preset)] + ["{}: {}".format(name, getattr(rules, name)) for name in RULE_NAMES])
        return rules, info
