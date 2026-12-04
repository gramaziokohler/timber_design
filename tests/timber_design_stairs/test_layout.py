import math

import pytest
from compas.geometry import Frame
from compas.geometry import Point
from compas.geometry import Vector

from timber_design_stairs import Balustrade
from timber_design_stairs import LLayout
from timber_design_stairs import Stair
from timber_design_stairs import StraightLayout
from timber_design_stairs import ULayout


def _stair(layout, **kwargs):
    return Stair(2800.0, 900.0, layout=layout, balustrade=Balustrade(), **kwargs)


@pytest.mark.parametrize("layout", [StraightLayout(), LLayout("left"), LLayout("right", split=7), ULayout("left"), ULayout("right", split=9)])
def test_flights_add_up_to_the_total_rise(layout):
    geometry = _stair(layout).solve()
    assert sum(f.riser_count for f in geometry.flights) == geometry.riser_count
    top = geometry.flights[-1]
    assert top.frame.point.z + top.rise == pytest.approx(2800.0)


@pytest.mark.parametrize("turn, expected", [("left", Vector(0, 1, 0)), ("right", Vector(0, -1, 0))])
def test_the_second_flight_of_an_l_layout_starts_at_the_landing_turned_90_degrees(turn, expected):
    geometry = _stair(LLayout(turn)).solve()
    first, second = geometry.flights
    landing = geometry.landings[0]
    assert second.frame.point.z == pytest.approx(first.rise) == pytest.approx(landing.z)
    assert second.frame.xaxis.dot(expected) == pytest.approx(1.0)
    assert landing.walking_length >= 900.0


@pytest.mark.parametrize("turn", ["left", "right"])
def test_the_second_flight_of_a_u_layout_runs_back_beside_the_first(turn):
    geometry = _stair(ULayout(turn)).solve()
    first, second = geometry.flights
    assert second.frame.xaxis.dot(first.frame.xaxis) == pytest.approx(-1.0)
    side = 1 if turn == "left" else -1
    # the centre lines of the two flights are one clear width plus the stairwell gap apart, on the turning side
    centre_1 = first.point(0, 450.0, 0)
    centre_2 = second.point(0, 450.0, 0)
    offset = Vector.from_start_end(centre_1, centre_2).dot(first.frame.yaxis)
    assert side * offset > 900.0


def test_u_layout_rejects_a_stairwell_too_narrow_for_stringers_and_newels():
    with pytest.raises(ValueError):
        _stair(ULayout(gap=50.0)).solve()


def test_l_layout_requires_two_risers_per_flight():
    with pytest.raises(ValueError):
        _stair(LLayout(split=1)).solve()


def test_rail_paths_of_a_right_turn_mirror_the_left_turn():
    left = _stair(LLayout("left")).solve().rail_paths
    right = _stair(LLayout("right")).solve().rail_paths
    assert len(left["right"]) == len(right["left"])
    assert [n.x for n in left["right"]] == pytest.approx([n.x for n in right["left"]])
    assert [900.0 - n.y for n in left["right"]] == pytest.approx([n.y for n in right["left"]])


def test_a_stair_frame_places_the_flights_in_the_world():
    frame = Frame(Point(1000, 2000, 500), Vector(0, 1, 0), Vector(-1, 0, 0))
    flight = Stair(2800.0, 900.0, frame=frame).solve().flights[0]
    assert list(flight.frame.point) == pytest.approx([1000, 2000, 500])
    assert flight.frame.xaxis.dot(Vector(0, 1, 0)) == pytest.approx(1.0)
    assert math.degrees(flight.slope) == pytest.approx(math.degrees(math.atan2(175.0, 280.0)))
