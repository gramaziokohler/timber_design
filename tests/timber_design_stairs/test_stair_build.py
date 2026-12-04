import itertools
import math

import pytest
from compas.data import json_dumps
from compas.data import json_loads
from compas_brep import Brep
from compas_timber.connections import TButtJoint
from compas_timber.connections import TTenonMortiseJoint
from compas_timber.connections import XNotchJoint
from compas_timber.fabrication import BirdsMouth
from compas_timber.fabrication import BTLxWriter
from compas_timber.fabrication import JackRafterCut
from compas_timber.fabrication import Pocket

from timber_design_stairs import Balustrade
from timber_design_stairs import CutStringers
from timber_design_stairs import HousedStringers
from timber_design_stairs import LLayout
from timber_design_stairs import MonoStringer
from timber_design_stairs import Stair
from timber_design_stairs import StraightLayout
from timber_design_stairs import ULayout
from timber_design_stairs._geometry import boxes_overlap

LAYOUTS = {
    "straight": StraightLayout,
    "l_left": lambda: LLayout("left"),
    "l_right": lambda: LLayout("right"),
    "u_left": lambda: ULayout("left"),
    "u_right": lambda: ULayout("right"),
}
SYSTEMS = {"housed": HousedStringers, "cut": CutStringers, "mono": MonoStringer}


def _make(layout, system, **kwargs):
    risers = system != "mono"
    stair = Stair(2800.0, 900.0, layout=LAYOUTS[layout](), stringers=SYSTEMS[system](), risers=risers, balustrade=Balustrade(), **kwargs)
    model = stair.build()
    return stair, model


@pytest.fixture(scope="module")
def built():
    cache = {}

    def get(layout, system):
        if (layout, system) not in cache:
            cache[(layout, system)] = _make(layout, system)
        return cache[(layout, system)]

    return get


def _count(stair, category):
    return len(stair.parts.get(category, []))


@pytest.mark.parametrize("layout, system", list(itertools.product(LAYOUTS, SYSTEMS)))
def test_every_layout_and_stringer_system_builds_without_joint_or_feature_errors(built, layout, system):
    stair, model = built(layout, system)
    assert stair.debug_info.joint_errors == []
    assert stair.debug_info.feature_errors == []
    assert stair.debug_info.warnings == []
    assert len(list(model.beams)) == sum(len(v) for v in stair.parts.values())


def test_a_straight_housed_stair_has_the_expected_parts(built):
    stair, _ = built("straight", "housed")
    n = stair.geometry.riser_count
    assert _count(stair, "stringer") == 2
    assert _count(stair, "tread") == n - 1
    assert _count(stair, "riser") == n
    assert _count(stair, "newel") == 4
    assert _count(stair, "handrail") == 2


def test_housed_treads_and_risers_are_pocketed_into_both_stringers(built):
    stair, model = built("straight", "housed")
    for part in stair.parts["tread"] + stair.parts["riser"]:
        joints = [j for j in model.get_joints_for_element(part) if isinstance(j, TButtJoint)]
        assert len(joints) == 2
        assert all(j.force_pocket and j.mill_depth == 15.0 for j in joints)
    for stringer in stair.parts["stringer"]:
        pockets = [f for f in stringer.features if isinstance(f, Pocket)]
        assert len(pockets) == _count(stair, "tread") + _count(stair, "riser")


def test_treads_have_a_groove_for_the_riser_below(built):
    stair, _ = built("straight", "housed")
    for tread in stair.parts["tread"]:
        grooves = [f for f in tread.features if isinstance(f, Pocket) and not f.is_joinery]
        assert len(grooves) == 1


@pytest.mark.parametrize("system, count", [("cut", 2), ("mono", 1)])
def test_cut_stringers_get_one_seat_notch_per_tread(built, system, count):
    stair, _ = built("straight", system)
    stringers = stair.parts["stringer"]
    assert len(stringers) == count
    for stringer in stringers:
        notches = [f for f in stringer.features if isinstance(f, BirdsMouth)]
        assert len(notches) == _count(stair, "tread")
        assert sum(isinstance(f, JackRafterCut) for f in stringer.features) >= 2


def test_open_riser_stairs_have_no_risers(built):
    stair, _ = built("straight", "mono")
    assert _count(stair, "riser") == 0


@pytest.mark.parametrize("layout", ["l_left", "u_right"])
def test_landing_stringers_butt_into_the_arrival_trimmer(built, layout):
    stair, model = built(layout, "housed")
    trimmers = stair.parts["landing_trimmer"]
    assert len(trimmers) == 4
    assert _count(stair, "landing_joist") >= 1
    assert _count(stair, "landing_board") >= 1
    first_flight_stringers = [s for s in stair.parts["stringer"] if s.attributes["flight"] == 0]
    for stringer in first_flight_stringers:
        others = [j.cross_beam for j in model.get_joints_for_element(stringer) if isinstance(j, TButtJoint)]
        assert any(o.attributes.get("edge") == "xmin" for o in others)


def test_housed_newels_are_notched_over_the_stringers(built):
    stair, model = built("straight", "housed")
    for newel in stair.parts["newel"]:
        notches = [j for j in model.get_joints_for_element(newel) if isinstance(j, XNotchJoint)]
        assert len(notches) == 1
        assert notches[0].solid_beam.attributes["category"] == "stringer"


def test_handrails_are_tenoned_into_newels_at_both_ends(built):
    stair, model = built("u_left", "housed")
    for rail in stair.parts["handrail"]:
        joints = [j for j in model.get_joints_for_element(rail) if isinstance(j, TTenonMortiseJoint)]
        assert len(joints) == 2


def test_balustrade_only_on_the_requested_side():
    stair = Stair(2800.0, 900.0, balustrade=Balustrade(sides=("right",)))
    stair.build()
    assert {b.attributes["side"] for b in stair.parts["newel"] + stair.parts["handrail"]} == {"right"}


def test_the_handrail_top_is_at_the_handrail_height_above_the_nosing_line(built):
    stair, _ = built("straight", "housed")
    flight = stair.geometry.flights[0]
    h = stair.balustrade.resolved_handrail_height(stair.rules)
    for rail in stair.parts["handrail"]:
        mid = rail.centerline.point_at(0.5)
        local = flight.frame.to_local_coordinates(mid)
        top = local[2] + rail.height / (2.0 * math.cos(flight.slope))
        assert top - flight.nosing_z(local[0], stair.nosing) == pytest.approx(h, abs=0.5)


def test_free_features_survive_model_serialization(built):
    _, model = built("l_right", "cut")
    free = sum(len([f for f in b.features if not f.is_joinery]) for b in model.beams)
    copy = json_loads(json_dumps(model))
    assert free > 0
    assert sum(len(b.features) for b in copy.beams) == free


def test_the_model_writes_to_btlx(built):
    _, model = built("u_left", "housed")
    xml = BTLxWriter().model_to_xml(model)
    assert "BirdsMouth" not in xml
    assert "Pocket" in xml and "JackRafterCut" in xml and "Mortise" in xml


def test_a_stair_round_trips_through_data():
    stair = Stair(2800.0, 900.0, layout=ULayout("right", gap=300.0), stringers=CutStringers(count=3), balustrade=Balustrade(rail_joint="butt"))
    copy = json_loads(json_dumps(stair))
    assert copy.layout.gap == 300.0 and copy.stringers.count == 3 and copy.balustrade.rail_joint == "butt"
    assert copy.solve().riser_count == stair.solve().riser_count


@pytest.mark.requires_occ
@pytest.mark.parametrize("layout, system", [("straight", "housed"), ("l_left", "housed"), ("u_right", "cut"), ("l_right", "mono")])
def test_no_two_parts_intersect_after_machining(built, layout, system):
    stair, model = built(layout, system)
    geometry = {}
    clashes = []
    for a, b in itertools.combinations(list(model.beams), 2):
        if not boxes_overlap(a.blank, b.blank, tolerance=0.5):
            continue
        for beam in (a, b):
            if beam not in geometry:
                geometry[beam] = beam.geometry
        volume = sum(abs(part.volume) for part in Brep.from_boolean_intersection(geometry[a], geometry[b]))
        if volume > 1000.0:  # mm3, ignores numerical slivers
            clashes.append((a.attributes["category"], b.attributes["category"], volume))
    assert clashes == []
