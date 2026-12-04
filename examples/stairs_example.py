"""Timber stairs with :mod:`timber_design_stairs`.

Scenarios (all lengths in mm):

1. Straight stair with housed stringers, closed risers, newels and handrails on both sides.
2. L-shaped stair turning left, cut (open) stringers, handrail on the outer side only.
3. U-shaped stair turning right, a single mono stringer, open risers and full balustrade.

Each scenario prints the solved step geometry, the part counts, rule violations and any joinery errors.
Pass a folder to also write one BTLx file per scenario::

    python examples/stairs_example.py [output_folder]

"""

import os
import sys

from compas.tolerance import TOL
from compas_timber.fabrication import BTLxWriter

from timber_design_stairs import Balustrade
from timber_design_stairs import CutStringers
from timber_design_stairs import HousedStringers
from timber_design_stairs import LLayout
from timber_design_stairs import MonoStringer
from timber_design_stairs import Stair
from timber_design_stairs import StairRules
from timber_design_stairs import StraightLayout
from timber_design_stairs import ULayout

TOL.unit = "MM"


def scenarios():
    return {
        "1_straight_housed": Stair(
            total_rise=2800.0,
            width=900.0,
            layout=StraightLayout(),
            stringers=HousedStringers(thickness=60.0, housing_depth=15.0),
            rules=StairRules.residential(),
            balustrade=Balustrade(sides=("left", "right")),
        ),
        "2_l_cut": Stair(
            total_rise=2950.0,
            width=1000.0,
            layout=LLayout(turn="left"),
            stringers=CutStringers(thickness=60.0, count=2),
            rules=StairRules.generic(),
            balustrade=Balustrade(sides=("right",)),
        ),
        "3_u_mono": Stair(
            total_rise=3000.0,
            width=1000.0,
            layout=ULayout(turn="right", gap=300.0),
            stringers=MonoStringer(thickness=140.0),
            risers=False,
            tread_thickness=60.0,
            rules=StairRules.public(),
            balustrade=Balustrade(),
        ),
    }


def report(name, stair, model):
    geometry = stair.geometry
    print("== {} ==".format(name))
    print(
        "  {} risers of {:.1f}, going {:.1f}, 2R+G = {:.1f}, flights {}".format(
            geometry.riser_count, geometry.riser, geometry.going, 2 * geometry.riser + geometry.going, [f.riser_count for f in geometry.flights]
        )
    )
    print("  parts: " + ", ".join("{} {}".format(len(beams), category) for category, beams in sorted(stair.parts.items())))
    print("  joints: {}".format(len(list(model.joints))))
    for violation in stair.debug_info.violations:
        print("  rule violation: {}".format(violation.message))
    for warning in stair.debug_info.warnings:
        print("  warning: {}".format(warning))
    for error in stair.debug_info.joint_errors:
        print("  joint error: {}".format(error))
    for beam, error in stair.debug_info.feature_errors:
        print("  feature error on {}: {}".format(beam.attributes.get("category"), error))


def main(output_folder=None):
    for name, stair in scenarios().items():
        model = stair.build()
        report(name, stair, model)
        if output_folder:
            path = os.path.join(output_folder, "{}.btlx".format(name))
            BTLxWriter().write(model, path)
            print("  wrote {}".format(path))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
