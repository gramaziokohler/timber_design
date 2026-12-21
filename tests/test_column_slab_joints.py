"""Tests for the column-to-slab joints and their detail: BeamPanelButtJoint, BeamPanelThroughJoint, ColumnSlabDetail.

A slab (mm, top face at z=3000, 240 thick, normal down) with three columns, found and joined the
way CT: Model does it (compute_topologies, then topology rules), and populated the way CT: Populate
Model does it (:func:`populate_model`).
"""

import pytest
from compas.data import json_dumps
from compas.data import json_loads
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polyline
from compas_joining.connections import JointTopology
from compas_timber.elements import Beam

from archkit.elements import Slab
from archkit.model import ArchModel
from archkit.panel_features import BeamConnectionInterface
from timber_design_populator import BeamPanelButtJoint
from timber_design_populator import BeamPanelThroughJoint
from timber_design_populator import ColumnSlabDetail
from timber_design_populator import populate_model
from timber_design_populator import stud_panel
from timber_design_populator.detail_sets import ColumnBearingDetailSet
from timber_design_populator.detail_sets import ColumnPenetrationDetailSet
from timber_design_rules import JointRuleSolver
from timber_design_rules import TopologyRule

TOP = 3000.0
THICKNESS = 240.0


def _column(x, y, z0, z1, size=200.0):
    return Beam.from_centerline(Line(Point(x, y, z0), Point(x, y, z1)), width=size, height=size)


def _rules(detail):
    return [
        TopologyRule(JointTopology.TOPO_END_FACE, BeamPanelButtJoint, detail=detail),
        TopologyRule(JointTopology.TOPO_THROUGH_FACE, BeamPanelThroughJoint, detail=detail),
    ]


@pytest.fixture
def building():
    """A slab with a column under it and one on it at the same place, and a column through it."""
    outline = Polyline([Point(0, 0, TOP), Point(4000, 0, TOP), Point(4000, 3000, TOP), Point(0, 3000, TOP), Point(0, 0, TOP)])
    slab = Slab.from_outline_thickness(outline, THICKNESS)
    below = _column(2000, 1500, 0, TOP)
    above = _column(2000, 1500, TOP, 2 * TOP)
    through = _column(1000, 1000, 0, 2 * TOP, size=160.0)
    model = ArchModel()
    for element in (slab, below, above, through):
        model.add_element(element)
    return model, slab, below, above, through


def _join(model, detail=None, max_distance=1.0):
    """What CT: Model does: find the topologies, apply the rules, process the joinery."""
    model.compute_topologies()
    errors, _ = JointRuleSolver(_rules(detail or ColumnSlabDetail()), max_distance=max_distance).apply_rules_to_model(model)
    assert not errors
    assert not model.process_joinery()
    return {joint.beam: joint for joint in model.joints if isinstance(joint, (BeamPanelButtJoint, BeamPanelThroughJoint))}


@pytest.mark.parametrize("max_distance", [0.5, 1.0, 10.0])
def test_rules_promote_the_solver_topologies(building, max_distance):
    model, slab, below, above, through = building
    joints = _join(model, max_distance=max_distance)
    assert isinstance(joints[below], BeamPanelButtJoint)
    assert isinstance(joints[above], BeamPanelButtJoint)
    assert isinstance(joints[through], BeamPanelThroughJoint)
    assert all(joint.panel is slab for joint in joints.values())


def test_butt_joint_faces(building):
    """The column below bears on the slab's underside (outline_b's face), the one above on its top."""
    model, slab, below, above, _ = building
    joints = _join(model)
    assert joints[below].face_index == 1
    assert joints[above].face_index == 0
    assert joints[below].cut_plane.point.z == pytest.approx(TOP - THICKNESS)
    assert joints[below].cut_plane.normal.z == pytest.approx(1.0)  # pointing away from the column, into the slab


def test_column_below_is_cut_at_the_underside(building):
    model, _, below, _, _ = building
    joints = _join(model)
    (cut,) = [f for f in below.features if f in joints[below].features]
    assert cut.start_x == pytest.approx(TOP - THICKNESS)


def test_interfaces_are_the_column_footprints(building):
    model, slab, below, above, through = building
    _join(model)
    interfaces = [f for f in slab.features if isinstance(f, BeamConnectionInterface)]
    assert len(interfaces) == 3
    by_beam = {i.beam_guid: i for i in interfaces}
    under = by_beam[str(below.guid)]
    assert under.face_index == 1
    assert not under.is_through
    assert by_beam[str(through.guid)].is_through
    xs = sorted(p[0] for p in under.outline.points[:-1])
    ys = sorted(p[1] for p in under.outline.points[:-1])
    assert xs[-1] - xs[0] == pytest.approx(200.0)
    assert ys[-1] - ys[0] == pytest.approx(200.0)
    assert under.outline.points[0][2] == pytest.approx(THICKNESS)  # panel-local: on outline_b's face


def test_joints_survive_serialization(building):
    model, *_ = building
    _join(model)
    copy = json_loads(json_dumps(model))
    joints = [j for j in copy.joints if isinstance(j, (BeamPanelButtJoint, BeamPanelThroughJoint))]
    assert len(joints) == 3
    assert all(isinstance(j.detail, ColumnSlabDetail) for j in joints)
    assert not [f for p in copy.panels for f in p.features if isinstance(f, BeamConnectionInterface)]  # recreated by the joints


def test_populate_builds_the_details(building):
    model, slab, below, above, through = building
    _join(model, ColumnSlabDetail(bearing_margin=20.0))
    populated, debug_info = populate_model(model, [stud_panel(slab, standard_beam_width=60.0, stud_spacing=625.0)])
    assert not debug_info.feature_errors
    assert not debug_info.joint_errors

    interfaces = populated[str(slab.guid)].interfaces
    sets = [type(i.detail_set) for i in interfaces]
    # the columns under and on the slab share one bearing pocket
    assert sets.count(ColumnBearingDetailSet) == 1
    assert sets.count(type(None)) == 1
    assert sets.count(ColumnPenetrationDetailSet) == 1

    categories = [e.attributes.get("category") for e in populated.elements() if isinstance(e, Beam)]
    # 200 + 2 * 20 = 240 along the joists: four 60 wide blocks
    assert categories.count("bearing_block") == 4
    assert categories.count("header") == 2
    assert categories.count("sill") == 2
    assert categories.count("king_stud") == 4

    # the columns are cut again on the populated copy, whose joinery features were not serialized
    column = populated[str(below.guid)]
    assert column.features


def test_bearing_pocket_is_a_whole_number_of_blocks(building):
    model, slab, *_ = building
    _join(model, ColumnSlabDetail(bearing_margin=25.0, block_width=80.0))
    populated, debug_info = populate_model(model, [stud_panel(slab, standard_beam_width=60.0, stud_spacing=625.0)])
    assert not debug_info.feature_errors
    blocks = [e for e in populated.elements() if isinstance(e, Beam) and e.attributes.get("category") == "bearing_block"]
    # 200 + 2 * 25 = 250 -> rounded up to 4 blocks of 80 = 320
    assert len(blocks) == 4
    assert all(b.width == pytest.approx(80.0) for b in blocks)


def test_detail_without_core_reports():
    from archkit.elements import LayerDefinition
    from archkit.elements import LayerStructure

    from timber_design_populator import PanelType
    from timber_design_populator import PlateAgent

    outline = Polyline([Point(0, 0, TOP), Point(4000, 0, TOP), Point(4000, 3000, TOP), Point(0, 3000, TOP), Point(0, 0, TOP)])
    slab = Slab.from_outline_thickness(outline, THICKNESS)
    model = ArchModel()
    model.add_element(slab)
    model.add_element(_column(2000, 1500, 0, TOP))
    _join(model)
    solid = PanelType("solid", layer_structure=LayerStructure([LayerDefinition("interior")]), agents=[PlateAgent(layer=(0,))])
    _, debug_info = populate_model(model, [solid.populator(slab)])
    assert any("no core layer" in str(e) for e in debug_info.feature_errors)


def test_detail_clone_and_supported_joints():
    detail = ColumnSlabDetail(bearing_margin=30.0, block_width=80.0, clearance=15.0, frame_width=100.0)
    clone = detail.clone()
    assert clone.__data__ == detail.__data__
    assert set(ColumnSlabDetail.SUPPORTED_JOINTS) == {BeamPanelButtJoint, BeamPanelThroughJoint}


# ------------------------------------------------------------------
# the alternative detail: built-up bearing joists
# ------------------------------------------------------------------


def _joists(populated, category):
    return [e for e in populated.elements() if isinstance(e, Beam) and e.attributes.get("category") == category]


def test_column_on_bearing_joists(building):
    from timber_design_populator import ColumnJoistDetail
    from timber_design_populator.detail_sets import ColumnJoistDetailSet

    model, slab, below, above, through = building
    _join(model, ColumnJoistDetail())
    populated, debug_info = populate_model(model, [stud_panel(slab, standard_beam_width=60.0, stud_spacing=625.0)])
    assert not debug_info.feature_errors
    assert not debug_info.joint_errors

    sets = [type(i.detail_set) for i in populated[str(slab.guid)].interfaces]
    # the columns under and on the slab share one set of bearing joists; the column through is framed as before
    assert sets.count(ColumnJoistDetailSet) == 1
    assert sets.count(ColumnPenetrationDetailSet) == 1

    joists = _joists(populated, "bearing_joist")
    # a 200 wide column on 60 wide joists: 4 of them, 240 wide, centred under it
    assert len(joists) == 4
    xs = sorted(j.centerline.midpoint[0] for j in joists)
    assert sum(xs) / len(xs) == pytest.approx(2000.0, abs=1.0)
    assert xs[-1] - xs[0] == pytest.approx(3 * 60.0)
    # full span, like the joists: across the whole slab (3000 along y), less the edge beams
    assert all(j.length > 2500.0 for j in joists)
    # no pocket: nothing across the joists under the column
    assert not _joists(populated, "bearing_block")
    assert len(_joists(populated, "header")) == 1  # the column through the slab only

    # the regular joists the bearing joists replace are gone, and none overlaps them
    studs = _joists(populated, "stud")
    for stud in studs:
        x = stud.centerline.midpoint[0]
        assert all(abs(x - j.centerline.midpoint[0]) >= 60.0 - 1e-6 for j in joists)


def test_bearing_joists_minimum_and_width(building):
    from timber_design_populator import ColumnJoistDetail

    model, slab, *_ = building
    _join(model, ColumnJoistDetail(joist_width=120.0, min_count=3))
    populated, debug_info = populate_model(model, [stud_panel(slab, standard_beam_width=60.0, stud_spacing=625.0)])
    assert not debug_info.feature_errors
    joists = _joists(populated, "bearing_joist")
    # 200 / 120 -> 2, raised to the minimum of 3
    assert len(joists) == 3
    assert all(j.width == pytest.approx(120.0) for j in joists)


def test_joist_detail_round_trips():
    from timber_design_populator import BearingJoistDetailAgent
    from timber_design_populator import ColumnJoistDetail

    detail = ColumnJoistDetail(margin=10.0, joist_width=80.0, min_count=3, clearance=15.0, frame_width=100.0)
    assert detail.clone().__data__ == detail.__data__
    assert json_loads(json_dumps(detail)).__data__ == detail.__data__
    band = Polyline([Point(0, 0, 0), Point(200, 0, 0), Point(200, 200, 0), Point(0, 200, 0), Point(0, 0, 0)])
    agent = BearingJoistDetailAgent(band=band, joist_width=80.0, min_count=3)
    assert agent.clone().__data__["min_count"] == 3
    assert "ColumnJoistDetail" in __import__("timber_design_gh").panel_joint_detail_classes()


def test_columns_on_one_joist_line_share_the_bearing_joists():
    from timber_design_populator import ColumnJoistDetail

    # two columns under the slab on one line along the joists (y), and one beside them
    outline = Polyline([Point(0, 0, TOP), Point(4000, 0, TOP), Point(4000, 3000, TOP), Point(0, 3000, TOP), Point(0, 0, TOP)])
    slab = Slab.from_outline_thickness(outline, THICKNESS)
    model = ArchModel()
    model.add_element(slab)
    for x, y in ((2000, 800), (2000, 2200), (2030, 1500)):
        model.add_element(_column(x, y, 0, TOP))
    _join(model, ColumnJoistDetail())
    populated, debug_info = populate_model(model, [stud_panel(slab, standard_beam_width=60.0, stud_spacing=625.0)])
    assert not debug_info.feature_errors
    joists = _joists(populated, "bearing_joist")
    xs = sorted(round(j.centerline.midpoint[0], 3) for j in joists)
    # the first column's four joists; the second's coincide and go; the third's are 30 off, so they overlap and go too
    assert len(xs) == 4
    assert len(set(xs)) == 4


def test_joist_detail_takes_a_float_count():
    """A Grasshopper slider gives the count as a float."""
    from timber_design_populator import ColumnJoistDetail
    from timber_design_populator.detail_sets import ColumnJoistDetailSet

    detail = ColumnJoistDetail(min_count=2.0)
    assert detail.min_count == 2 and isinstance(detail.min_count, int)
    assert isinstance(ColumnJoistDetailSet(min_count=3.0).min_count, int)
