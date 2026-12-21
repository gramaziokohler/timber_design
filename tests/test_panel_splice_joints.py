"""Tests for dividing panels and the splice joints between the pieces: PanelSpliceJoint, SplicePanelJointDetail.

A layered wall (mm, 6000 long, 2800 high) divided into strips, joined the way CT: Model does it
(compute_topologies, then a topology rule), and populated the way CT: Populate Model does it.
"""

import pytest
from compas.data import json_dumps
from compas.data import json_loads
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polyline
from compas.geometry import Vector
from compas.geometry import dot_vectors
from compas_joining.connections import JointTopology

from archkit.connections import PanelSpliceJoint
from archkit.elements import LayerDefinition
from archkit.elements import LayerRole
from archkit.elements import LayerStructure
from archkit.elements import Slab
from archkit.elements import Wall
from archkit.model import ArchModel
from timber_design_populator import SplicePanelJointDetail
from timber_design_populator import populate_model
from timber_design_populator import stud_panel
from timber_design_populator.detail_sets import SplicePanelJointDetailSet
from timber_design_rules import JointRuleSolver
from timber_design_rules import TopologyRule

LENGTH = 6000.0
LAYERS = LayerStructure([LayerDefinition("exterior", 20.0), LayerDefinition("core"), LayerDefinition("interior", 15.0)])


def _wall(**kwargs):
    window = Polyline([[2400, 0, 900], [3600, 0, 900], [3600, 0, 2100], [2400, 0, 2100], [2400, 0, 900]])
    return Wall.from_line(Line([0, 0, 0], [LENGTH, 0, 0]), 2800, 200, justification="exterior", openings=[window], layer_structure=LAYERS, category="wall", **kwargs)


def _join(panels, detail=None):
    model = ArchModel()
    for panel in panels:
        model.add_element(panel)
    model.compute_topologies()
    rules = [TopologyRule(JointTopology.TOPO_EDGE_EDGE_COPLANAR, PanelSpliceJoint, detail=detail or SplicePanelJointDetail())]
    errors, _ = JointRuleSolver(rules).apply_rules_to_model(model)
    assert not errors
    assert not model.process_joinery()
    return model, [j for j in model.joints if isinstance(j, PanelSpliceJoint)]


def _x_range(polyline):
    xs = [p[0] for p in polyline.points]
    return min(xs), max(xs)


def test_pieces_are_coplanar_edge_edge():
    pieces = _wall().divide(max_length=2500)
    model, joints = _join(pieces)
    assert len(joints) == 2
    assert all(j.topology == JointTopology.TOPO_EDGE_EDGE_COPLANAR for j in joints)


def test_splice_plane_and_interfaces():
    pieces = _wall().divide(max_length=2500)
    model, joints = _join(pieces)
    for joint in joints:
        plane = joint.splice_plane
        # the envelopes meet on the splice plane
        assert plane.point[0] == pytest.approx(max(_x_range(joint.panel_a.outline_a)[0], _x_range(joint.panel_b.outline_a)[0]))
        for interface, panel, sign in ((joint.interface_a, joint.panel_a, 1.0), (joint.interface_b, joint.panel_b, -1.0)):
            normal = interface.frame.normal.transformed(panel.modeltransformation)
            # each interface faces out of its panel, into the other one
            assert dot_vectors(normal, plane.normal) == pytest.approx(sign)


def test_populated_layers_are_stepped():
    pieces = _wall().divide(max_length=2500)
    model, joints = _join(pieces, SplicePanelJointDetail(exterior_offset=100.0, core_offset=0.0, interior_offset=-100.0))
    populated, debug_info = populate_model(model, [stud_panel(p, standard_beam_width=60.0, stud_spacing=625.0) for p in pieces])
    assert not debug_info.feature_errors
    assert not debug_info.joint_errors

    for joint in joints:
        x = joint.splice_plane.point[0]
        step = 100.0  # along +X, whichever panel is panel_a
        for panel_guid, is_a in ((str(joint.panel_a.guid), True), (str(joint.panel_b.guid), False)):
            panel = populated[panel_guid]
            assert all(isinstance(i.detail_set, SplicePanelJointDetailSet) for i in panel.interfaces)
            layers = {layer.role: layer for layer in panel.layers}
            for role, offset in ((LayerRole.EXTERIOR, step), (LayerRole.CORE, 0.0), (LayerRole.INTERIOR, -step)):
                low, high = _x_range(layers[role].outline_a)
                # the layer ends on the splice plane moved by its offset, on both sides of the joint
                assert min(abs(low - (x + offset)), abs(high - (x + offset))) < 1e-6


def test_two_neighbours_on_one_edge_agree():
    """A panel whose edge meets two panels side by side gets the same layer divisions from both splices."""
    left, right = _wall().split(_split_plane(3000.0))
    bottom, top = left.divide(positions=[1400.0], direction=Vector(0, 0, 1))
    pieces = [bottom, top, right]
    model, joints = _join(pieces)
    assert len(joints) == 3
    populated, debug_info = populate_model(model, [stud_panel(p, standard_beam_width=60.0, stud_spacing=625.0) for p in pieces])
    assert not debug_info.feature_errors
    layers = {layer.role: layer for layer in populated[str(right.guid)].layers}
    assert _x_range(layers[LayerRole.EXTERIOR].outline_a)[0] == pytest.approx(3100.0)
    assert _x_range(layers[LayerRole.INTERIOR].outline_a)[0] == pytest.approx(2900.0)


def test_core_only_partner_is_reported():
    wall = _wall()
    left, right = wall.split(_split_plane(3000.0))
    right.layer_structure = LayerStructure()  # the default: only a core
    model, joints = _join([left, right])
    populated, debug_info = populate_model(model, [stud_panel(p, standard_beam_width=60.0) for p in (left, right)])
    assert any("has no exterior layer" in str(e) for e in debug_info.feature_errors)


def test_joints_survive_serialization():
    model, joints = _join(_wall().divide(max_length=2500))
    copy = json_loads(json_dumps(model))
    copied = [j for j in copy.joints if isinstance(j, PanelSpliceJoint)]
    assert len(copied) == 2
    assert all(isinstance(j.detail, SplicePanelJointDetail) for j in copied)


def test_slab_strips():
    outline = Polyline([Point(0, 0, 3000), Point(9000, 0, 3000), Point(9000, 6000, 3000), Point(0, 6000, 3000), Point(0, 0, 3000)])
    strips = Slab.from_outline_thickness(outline, 300).divide(max_length=2500, direction=Vector(0, 1, 0))
    assert len(strips) == 3
    assert all(isinstance(s, Slab) for s in strips)
    _, joints = _join(strips)
    assert len(joints) == 2


def test_detail_clone_and_supported_joints():
    detail = SplicePanelJointDetail(exterior_offset=50.0, core_offset=10.0, interior_offset=0.0)
    assert detail.clone().__data__ == detail.__data__
    assert detail.SUPPORTED_JOINTS == (PanelSpliceJoint,)


def _split_plane(x):
    from compas.geometry import Plane

    return Plane(Point(x, 0, 0), Vector(1, 0, 0))
