"""comparch and compas_timber elements in one ArchModel: they meet through the element kinds of compas_joining."""

from compas.geometry import Point
from compas.geometry import Polyline
from compas_timber.connections import JointTopology
from compas_timber.connections import LButtJoint
from compas_timber.elements import Beam
from compas_timber.elements import Plate
from compas_timber.fabrication import BTLxWriter

from comparch.elements import CompositeBeam
from comparch.elements import Panel
from comparch.model import ArchModel


def _corner_outlines():
    outline_a = Polyline([Point(0, 0, 0), Point(0, 20, 0), Point(10, 20, 0), Point(10, 0, 0), Point(0, 0, 0)])
    outline_b = Polyline([Point(0, 10, 0), Point(10, 10, 0), Point(20, 20, 10), Point(0, 20, 10), Point(0, 10, 0)])
    return outline_a, outline_b


def test_panel_and_plate_find_a_candidate():
    outline_a, outline_b = _corner_outlines()
    panel = Panel.from_outline_thickness(outline_a, 1)
    plate = Plate.from_outline_thickness(outline_b, 1)
    model = ArchModel()
    model.add_elements([panel, plate])

    model.compute_topologies()

    (candidate,) = model.joint_candidates
    assert candidate.topology == JointTopology.TOPO_EDGE_FACE
    assert candidate.element_a is plate  # the plate's edge meets the panel's face
    assert candidate.info_for(plate).role == "edge"
    assert candidate.info_for(panel).role == "face"


def test_composite_beam_and_beam_find_a_candidate():
    main = Beam.from_endpoints(Point(0, 0, 0), Point(100, 0, 0), 10, 20)
    cross = CompositeBeam.from_endpoints(Point(0, -50, 0), Point(0, 50, 0), 10, 20)
    model = ArchModel()
    model.add_elements([main, cross])

    model.compute_topologies()

    (candidate,) = model.joint_candidates
    assert candidate.topology == JointTopology.TOPO_T
    assert candidate.elements == (main, cross)
    assert candidate.info_for(main).role == "main"
    assert candidate.info_for(cross).role == "cross"


def test_btlx_export_of_an_arch_model():
    beam_a = Beam.from_endpoints(Point(0, 0, 0), Point(100, 0, 0), 10, 20)
    beam_b = Beam.from_endpoints(Point(100, 0, 0), Point(100, 100, 0), 10, 20)
    outline_a, _ = _corner_outlines()
    model = ArchModel()
    model.add_elements([beam_a, beam_b, Panel.from_outline_thickness(outline_a, 1)])
    LButtJoint.create(model, beam_a, beam_b)
    model.process_joinery()

    btlx = BTLxWriter().model_to_xml(model)

    # the beams are parts, the panel is not a BTLx part
    assert btlx.count("<Part ") == 2
