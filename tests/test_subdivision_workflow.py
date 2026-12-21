"""The subdivision workflow, as CT: Model, CT: Subdivide Model and CT: Populate Model run it.

A full-size floor slab on a column grid (CT beams, one under and one on it at every grid point), joined as it is
(CT: Model), then subdivided and joined again (subdivide_and_join), then populated with populators made for the
full-size slab.
"""

from collections import Counter

import pytest
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polyline
from compas_joining.connections import JointTopology
from compas_timber.elements import Beam

from archkit.elements import CompositeBeam
from archkit.elements import LayerDefinition
from archkit.elements import LayerStructure
from archkit.elements import Slab
from archkit.model import ArchModel
from archkit.subdivision import MeshSubdivision
from archkit.subdivision import SubdivisionRule
from archkit.subdivision import VoronoiSubdivision
from timber_design_populator import BeamPanelBearingJoint
from timber_design_populator import BeamPanelButtJoint
from timber_design_populator import BeamColumnButtJoint
from timber_design_populator import BeamPanelThroughJoint
from timber_design_populator import ColumnBeamBearingJoint
from timber_design_populator import ColumnSlabDetail
from timber_design_populator import SplicePanelJointDetail
from timber_design_populator import populate_model
from timber_design_populator import stud_panel
from timber_design_populator import subdivide_and_join
from timber_design_rules import JointRuleSolver
from timber_design_rules import TopologyRule

TOP = 3000.0
THICKNESS = 300.0
LAYERS = LayerStructure([LayerDefinition("exterior", 25.0), LayerDefinition("core"), LayerDefinition("interior", 15.0)])


def _rules():
    detail = ColumnSlabDetail()
    return [
        TopologyRule(JointTopology.TOPO_END_FACE, BeamPanelButtJoint, detail=detail),
        TopologyRule(JointTopology.TOPO_THROUGH_FACE, BeamPanelThroughJoint, detail=detail),
        TopologyRule(JointTopology.TOPO_FACE_FACE, BeamPanelBearingJoint),
        TopologyRule(JointTopology.TOPO_T, BeamColumnButtJoint),
    ]


def _build(strategy, xs=(0.0, 4800.0, 9600.0), ys=(0.0, 4200.0), overhang=600.0, points=None):
    model = ArchModel()
    points = points or [(x, y) for x in xs for y in ys]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, x1, y0, y1 = min(xs) - overhang, max(xs) + overhang, min(ys) - overhang, max(ys) + overhang
    outline = Polyline([Point(x0, y0, TOP), Point(x1, y0, TOP), Point(x1, y1, TOP), Point(x0, y1, TOP), Point(x0, y0, TOP)])
    slab = Slab.from_outline_thickness(outline, THICKNESS, layer_structure=LAYERS, category="floor")
    model.add_element(slab)
    below, above = [], []
    for x, y in points:
        below.append(Beam.from_centerline(Line(Point(x, y, 0), Point(x, y, TOP - THICKNESS)), width=200, height=200, category="column"))
        above.append(Beam.from_centerline(Line(Point(x, y, TOP), Point(x, y, 2 * TOP)), width=200, height=200, category="column"))
    for column in below + above:
        model.add_element(column)

    # CT: Model: the full-size model, joined
    model.compute_topologies()
    solver = JointRuleSolver(_rules(), max_distance=1.0)
    errors, _ = solver.apply_rules_to_model(model)
    assert not errors
    assert not model.process_joinery()
    assert _joints(model)["BeamPanelButtJoint"] == 2 * len(points)  # every column on the full-size slab

    # CT: Subdivide Model
    rule = SubdivisionRule(strategy, category="floor", splice_detail=SplicePanelJointDetail())
    divided, debug_info, messages = subdivide_and_join(model, [rule], _rules(), max_distance=1.0)
    assert not debug_info.joint_errors
    by_guid = {str(e.guid): e for e in divided.elements()}
    slab = by_guid[str(slab.guid)]
    below = [by_guid[str(c.guid)] for c in below]
    above = [by_guid[str(c.guid)] for c in above]
    # the full-size slab is the group of its pieces, and has no joints left
    assert slab.attributes["subdivided"]
    assert not divided.get_joints_for_element(slab)
    return divided, slab, below, above, messages


def _joints(model):
    return Counter(type(j).__name__ for j in model.joints)


def test_voronoi_workflow():
    model, slab, below, above, messages = _build(VoronoiSubdivision())
    assert not messages
    joints = _joints(model)
    assert joints["PanelSpliceJoint"] == 7  # 2 x 3 cells
    assert joints["BeamPanelButtJoint"] == 12  # every column in its own cell
    assert all(j.panel.parent is slab for j in model.joints if isinstance(j, BeamPanelButtJoint))
    populated, debug_info = populate_model(model, [stud_panel(slab, standard_beam_width=60.0, stud_spacing=625.0)])
    assert not debug_info.feature_errors
    assert not debug_info.joint_errors
    pieces = [p for p in populated.panels if p.parent is not None and str(p.parent.guid) == str(slab.guid)]
    assert len(pieces) == 6
    assert all(any(c for c in p.children) for p in pieces)  # the layers go under the pieces
    categories = Counter(e.attributes.get("category") for e in populated.elements() if isinstance(e, Beam))
    assert categories["bearing_block"] > 0  # the pockets under and over the columns


def test_mesh_workflow():
    # two beam lines, both outer: the slab spans between them and cantilevers past them, in strips across the beams
    model, slab, below, above, messages = _build(MeshSubdivision(beam_width=200, beam_height=400, max_panel_width=4000))
    assert not messages
    joints = _joints(model)
    beams = [e for e in model.elements() if isinstance(e, CompositeBeam)]
    assert len(beams) == 4  # two column lines along x, two spans each
    assert joints["BeamColumnButtJoint"] == 8  # every beam end, at its column
    assert joints["BeamPanelBearingJoint"] == 8  # every beam under the two strips it reaches
    assert joints["BeamPanelButtJoint"] == 12  # every column, above and below, on its strip
    assert joints["PanelSpliceJoint"] == 2  # three strips

    # the columns below run past the beams up to the slab, and the beams stop at the columns' faces
    for column in below:
        names = Counter(type(j).__name__ for j in model.get_joints_for_element(column))
        assert names["BeamPanelButtJoint"] == 1
        assert names["BeamColumnButtJoint"] in (1, 2)
        assert not any(isinstance(j, ColumnBeamBearingJoint) for j in model.get_joints_for_element(column))
        assert max(p[2] for p in column.blank.points) == pytest.approx(TOP - THICKNESS)
    for beam in beams:
        joint = [j for j in model.get_joints_for_element(beam) if isinstance(j, BeamColumnButtJoint)]
        assert len(joint) == 2 and all(j.beam is beam for j in joint)  # the beam is main
        assert beam.blank_length == pytest.approx(4800.0 - 200.0)  # half a column width off each end

    populated, debug_info = populate_model(model, [stud_panel(slab, standard_beam_width=60.0, stud_spacing=625.0)])
    assert not debug_info.feature_errors
    assert not debug_info.joint_errors
    pieces = [p for p in populated.panels if p.parent is not None and str(p.parent.guid) == str(slab.guid)]
    assert len(pieces) == 3
    for piece in pieces:
        xs = [p[0] for p in piece.outline_a.points]
        ys = [p[1] for p in piece.outline_a.points]
        assert max(xs) - min(xs) == pytest.approx(10800.0 / 3)  # the slab's 10800 in three equal strips
        assert max(ys) - min(ys) == pytest.approx(5400.0)  # across both beams, out to both edges
    # the bearing interfaces are the beam strips under each panel: the full beam width, as it crosses the beams
    for piece in pieces:
        strips = [i for i in piece.interfaces if getattr(i, "beam_guid", None) in {str(b.guid) for b in beams}]
        for strip in strips:
            xs = [p[0] for p in strip.outline.points]
            ys = [p[1] for p in strip.outline.points]
            assert min(max(xs) - min(xs), max(ys) - min(ys)) == pytest.approx(200.0)


def test_column_beam_joint_order_and_compatibility():
    beam = CompositeBeam.from_centerline(Line(Point(0, 0, 2500), Point(4800, 0, 2500)), 200, 400)
    column = Beam.from_centerline(Line(Point(0, 0, 0), Point(0, 0, 2700)), width=200, height=200)
    joint = ColumnBeamBearingJoint(beam, column)
    assert joint.column is column
    assert joint.bearing_plane.point[2] == pytest.approx(2300.0)
    assert ColumnBeamBearingJoint.check_elements_compatibility([beam, column])
    other = CompositeBeam.from_centerline(Line(Point(0, 0, 0), Point(0, 0, 2700)), 200, 200)
    assert not ColumnBeamBearingJoint.check_elements_compatibility([beam, other])
    timber = Beam.from_centerline(Line(Point(0, 0, 2500), Point(4800, 0, 2500)), width=200, height=400)
    assert not ColumnBeamBearingJoint.check_elements_compatibility([timber, column])  # timber framing is left alone


def test_beam_column_butt_joint_order_and_plane():
    beam = CompositeBeam.from_centerline(Line(Point(0, 0, 2500), Point(4800, 0, 2500)), 200, 400)
    column = Beam.from_centerline(Line(Point(0, 0, 0), Point(0, 0, 2700)), width=200, height=200)
    joint = BeamColumnButtJoint(column, beam)  # either order
    assert joint.beam is beam and joint.column is column
    assert joint.cutting_plane.point[0] == pytest.approx(100.0)
    joint.add_extensions()
    assert beam.blank_length == pytest.approx(4700.0)
    assert min(p[0] for p in beam.blank.points) == pytest.approx(100.0)
    assert BeamColumnButtJoint.check_elements_compatibility([beam, column])
    timber = Beam.from_centerline(Line(Point(0, 0, 2500), Point(4800, 0, 2500)), width=200, height=400)
    assert not BeamColumnButtJoint.check_elements_compatibility([timber, column])


def test_bearing_joint_on_a_beam_trimmed_off_the_panel():
    """Topology finding sees a beam's untrimmed blank: once it is trimmed to its column, it may not reach a piece it
    touched only inside the column. That bearing joint adds no interface, and is no error."""
    model = ArchModel()
    outline = Polyline([Point(0, 0, TOP), Point(4000, 0, TOP), Point(4000, 4000, TOP), Point(0, 4000, TOP), Point(0, 0, TOP)])
    slab = Slab.from_outline_thickness(outline, THICKNESS, category="floor")
    z = TOP - THICKNESS - 200.0
    beam = CompositeBeam.from_centerline(Line(Point(-4800, 2000, z), Point(50, 2000, z)), 200, 400)
    column = Beam.from_centerline(Line(Point(50, 2000, 0), Point(50, 2000, TOP - THICKNESS)), width=200, height=200)
    model.add_elements([slab, beam, column])
    model.add_joint(BeamColumnButtJoint(beam, column, location=Point(50, 2000, z)))
    joint = BeamPanelBearingJoint(beam, slab, topology=JointTopology.TOPO_FACE_FACE)
    model.add_joint(joint)
    assert not model.process_joinery()
    assert max(p[0] for p in beam.blank.points) == pytest.approx(-50.0)  # trimmed off the slab
    assert joint.interface is None and not joint.features


def test_wall_across_a_cut_is_joined_to_both_pieces():
    """A wall standing across a Voronoi cut sits partly on each piece: both get a T, from the inherited candidate's
    edges (topology finding alone does not see a partial T: it tests the wall edge's midpoint)."""
    from archkit.connections import PanelTButtJoint
    from archkit.elements import Wall

    model = ArchModel()
    outline = Polyline([Point(-600, -600, TOP), Point(5400, -600, TOP), Point(5400, 600, TOP), Point(-600, 600, TOP), Point(-600, -600, TOP)])
    slab = Slab.from_outline_thickness(outline, THICKNESS, category="floor")
    model.add_element(slab)
    for x in (0.0, 4800.0):
        model.add_element(Beam.from_centerline(Line(Point(x, 0, 0), Point(x, 0, TOP - THICKNESS)), width=200, height=200, category="column"))
    wall = Wall.from_line(Line([1000, 0, TOP], [3000, 0, TOP]), 2700, 200, category="wall")
    model.add_element(wall)
    rules = _rules() + [TopologyRule(JointTopology.TOPO_EDGE_FACE, PanelTButtJoint)]
    model.compute_topologies()
    solver = JointRuleSolver(rules, max_distance=1.0)
    errors, _ = solver.apply_rules_to_model(model)
    assert not errors

    divided, debug_info, _ = subdivide_and_join(model, [SubdivisionRule(VoronoiSubdivision(), category="floor")], rules, max_distance=1.0)
    assert not debug_info.joint_errors
    wall = next(e for e in divided.elements() if isinstance(e, Wall))
    t_joints = [j for j in divided.get_joints_for_element(wall) if isinstance(j, PanelTButtJoint)]
    assert len(t_joints) == 2
    assert all(j.panel_b.parent is not None for j in t_joints)  # on the pieces


def _irregular_grid(bay_x=4800.0, bay_y=4200.0, jitter=600.0, seed=1):
    """The irregular layout of PP_SUBDIVISION_LAYOUTS: a 4 x 3 grid with the inner columns moved at random."""
    import random

    rng = random.Random(seed)
    grid = [(i, j) for i in range(4) for j in range(3)]
    return [(i * bay_x + (rng.uniform(-jitter, jitter) if 0 < i < 3 else 0), j * bay_y + (rng.uniform(-jitter, jitter) if j == 1 else 0)) for i, j in grid]


def test_mesh_on_an_irregular_grid_bears_on_concave_pieces():
    # one-way strips between skewed beam lines: the pieces are concave, and every beam bears on the two beside it
    model, slab, below, above, messages = _build(MeshSubdivision(beam_width=200, beam_height=400), points=_irregular_grid())
    pieces = [p for p in model.panels if p.parent is slab]
    assert any(len(p.outline_a.points) > 5 for p in pieces)  # not all rectangles
    bearings = [j for j in model.joints if isinstance(j, BeamPanelBearingJoint)]
    assert bearings
    for joint in bearings:
        joint.create_interface()  # the strip of the beam under each piece (would raise on a concave piece before)


def test_clipping_against_a_concave_panel():
    from timber_design_populator.beam_panel_joints.column_beam_joints import clip_convex
    from timber_design_populator.detail_sets.column_slab_detail_sets import clip_to_panel

    def area(poly):
        return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))) / 2.0

    # an L: 0..4000 x 0..1000, plus 0..1000 x 1000..4000
    ell = [(0, 0), (4000, 0), (4000, 1000), (1000, 1000), (1000, 4000), (0, 4000)]
    strip = [(500, -100), (3000, -100), (3000, 1500), (500, 1500)]  # over the inner corner
    assert area(clip_convex(ell, strip)) == pytest.approx(2500 * 1000 + 500 * 500)

    outline = Polyline([Point(x, y, TOP) for x, y in ell + [ell[0]]])
    panel = Slab.from_outline_thickness(outline, THICKNESS, category="floor")
    # a 400 x 400 column footprint centred on the notch's inner edge (x = 1000): half of it is on the panel
    centre = Point(1000, 2500, TOP).transformed(panel.modeltransformation.inverse())
    cx, cy = centre[0], centre[1]
    footprint = Polyline([Point(cx - 200, cy - 200, 0), Point(cx + 200, cy - 200, 0), Point(cx + 200, cy + 200, 0), Point(cx - 200, cy + 200, 0), Point(cx - 200, cy - 200, 0)])
    clipped = clip_to_panel(footprint, panel)
    assert area([(p[0], p[1]) for p in clipped.points[:-1]]) == pytest.approx(200 * 400)
