import pytest

from timber_design_stairs import Balustrade
from timber_design_stairs import MonoStringer
from timber_design_stairs import Stair
from timber_design_stairs import StairRuleError
from timber_design_stairs import StairRules
from timber_design_stairs import solve_steps


def test_presets_differ_in_riser_and_going_limits():
    residential = StairRules.residential()
    public = StairRules.public()
    assert public.riser_max < residential.riser_max
    assert public.going_min > residential.going_min
    assert StairRules.generic(riser_max=190.0).riser_max == 190.0


def test_rules_round_trip_through_data():
    rules = StairRules.public(max_risers_per_flight=15)
    copy = StairRules.__from_data__(rules.__data__)
    assert copy.__data__ == rules.__data__


@pytest.mark.parametrize("total_rise", [2400.0, 2600.0, 2800.0, 3000.0, 3300.0])
def test_solve_steps_finds_a_compliant_riser_count_with_the_target_step_length(total_rise):
    rules = StairRules.generic()
    n, r, g = solve_steps(total_rise, rules)
    assert n * r == pytest.approx(total_rise)
    assert rules.riser_min <= r <= rules.riser_max
    assert rules.going_min <= g <= rules.going_max
    assert 2 * r + g == pytest.approx(rules.step_length_target)


def test_solve_steps_respects_a_forced_riser_count_and_going():
    n, r, g = solve_steps(2800.0, StairRules.generic(), riser_count=14, going=250.0)
    assert (n, r, g) == (14, 200.0, 250.0)


def test_a_compliant_stair_has_no_violations():
    assert Stair(2800.0, 900.0, balustrade=Balustrade()).check() == []


def test_a_steep_stair_violates_riser_and_step_length_rules():
    stair = Stair(2800.0, 900.0, riser_count=12, going=200.0)
    rules = {v.rule for v in stair.check()}
    assert {"riser", "going", "step_length"} <= rules


def test_a_long_straight_flight_violates_the_max_risers_rule():
    stair = Stair(4000.0, 900.0)
    violations = [v for v in stair.check() if v.rule == "max_risers_per_flight"]
    assert violations and violations[0].flight_index == 0


def test_an_open_riser_stair_reports_the_gap_between_treads():
    stair = Stair(2800.0, 900.0, stringers=MonoStringer(), risers=False)
    assert "max_open_riser_gap" in {v.rule for v in stair.check()}


def test_handrail_height_outside_the_range_is_reported():
    stair = Stair(2800.0, 900.0, balustrade=Balustrade(handrail_height=800.0))
    assert "handrail_height" in {v.rule for v in stair.check()}


def test_strict_build_raises_on_violations():
    with pytest.raises(StairRuleError):
        Stair(2800.0, 600.0).build(strict=True)
