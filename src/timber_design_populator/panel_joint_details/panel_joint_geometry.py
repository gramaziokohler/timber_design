"""Cross-panel geometry for the panel joint details.

Computed from each panel's envelope and its :class:`~timber_design_populator.PanelType`'s layer
slots (:meth:`~timber_design_arch.elements.LayerStructure.resolve`), so the panels need no layers.
Everything is returned in one panel's local frame (its populator space): the detail sees both
panels, and hands each one its half in its own coordinates.

A layer is the slice of its panel's envelope between two through-thickness levels: its outlines
interpolate the panel's outlines, and its faces are the panel's planes moved along the panel
normal.  That is how :class:`~timber_design_arch.elements.Layer` builds them, so the slices here
match the layers the populator builds later.
"""

from __future__ import annotations

from compas.geometry import Plane
from compas.geometry import Point
from compas.geometry import Polyline
from compas.geometry import Vector
from compas.geometry import closest_point_on_line
from compas.geometry import dot_vectors
from compas.geometry import intersection_plane_plane
from compas_timber.utils import get_polyline_segment_perpendicular_vector

from timber_design_arch.elements import LayerRole

STAGGER_ROLES = (LayerRole.EXTERIOR, LayerRole.CORE, LayerRole.INTERIOR)


# ------------------------------------------------------------------
# layer slices
# ------------------------------------------------------------------


def root_slots(panel, panel_type):
    """``{role: LayerSlot}`` of the root layers *panel_type* gives *panel*."""
    slots = panel_type.layer_structure.resolve(panel.thickness)
    return {slot.role: slot for slot in slots if len(slot.layer_path) == 1 and slot.role is not None}


def slice_outline(panel, level):
    """*panel*'s outline at *level* through its thickness (from ``outline_a``), in its local frame."""
    t = level / panel.thickness
    outline_a = panel.plate_geometry.outline_a
    outline_b = panel.plate_geometry.outline_b
    return Polyline([a * (1.0 - t) + b * t for a, b in zip(outline_a.points, outline_b.points)])


def slice_planes(panel, slot):
    """The two faces of *panel*'s layer *slot*, in world space."""
    return tuple(Plane(Point(0, 0, level), Vector(0, 0, 1)).transformed(panel.modeltransformation) for level in (slot.start, slot.end))


# ------------------------------------------------------------------
# detail geometry
# ------------------------------------------------------------------


def layer_stagger(panel, panel_type, partner, partner_type, edge_index, main):
    """The extension of each of *panel*'s role layers at *edge_index*, against *partner*'s layers.

    Each pair of same-role layers is butt-jointed on its own, like a plate L-butt: the layer that
    *butts* stops at the near face of the partner's layer, the layer that *passes* runs on to its
    far face.  The core of the main panel butts; on the exterior and interior it is the other
    way round, so the cladding layers wrap the corner.

    Parameters
    ----------
    panel, partner : :class:`~timber_design_arch.elements.Panel`
        In a model, their envelopes shaped by the joint.
    panel_type, partner_type : :class:`~timber_design_populator.PanelType`
        The types the panels are built as.
    edge_index : int
        *panel*'s edge at the joint.
    main : bool
        Whether *panel* is the joint's main panel.

    Returns
    -------
    tuple[list[dict], list[str]]
        ``{"layer_path": tuple, "plane": Plane}`` per layer, planes in *panel*'s local frame,
        and a message per role layer missing on either panel.
    """
    to_local = panel.modeltransformation.inverse()
    slots = root_slots(panel, panel_type)
    partner_slots = root_slots(partner, partner_type)
    extensions = []
    messages = []
    for role in STAGGER_ROLES:
        slot = slots.get(role)
        partner_slot = partner_slots.get(role)
        if slot is None or partner_slot is None:
            missing = "this" if slot is None else "the partner"
            messages.append("both panels need a {} layer; it is missing on {} panel's type.".format(role.value, missing))
            continue
        outline = slice_outline(panel, slot.start)
        partner_planes = [plane.transformed(to_local) for plane in slice_planes(partner, partner_slot)]
        butts = main if role == LayerRole.CORE else not main
        extensions.append({"layer_path": tuple(slot.layer_path), "plane": _butt_plane(outline, edge_index, partner_planes, butts)})
    return extensions, messages


def _butt_plane(outline, edge_index, partner_planes, butts):
    """The partner layer face this layer's edge moves to: the near one if it butts, the far one if it passes."""
    outward = get_polyline_segment_perpendicular_vector(outline, edge_index)
    segment = outline.lines[edge_index]
    normal = partner_planes[0].normal
    sign = 1.0 if dot_vectors(normal, outward) >= 0 else -1.0

    def reach(plane):  # how far out past this edge the plane lies
        return sign * dot_vectors(Vector.from_start_end(segment.midpoint, plane.point), normal)

    near, far = sorted(partner_planes, key=reach)
    return near if butts else far


def backing_stud_lines(panel, panel_type, partner, inset=0.0):
    """Where backing studs go in *panel*'s core: centred on each line where a face of *partner* meets it.

    Parameters
    ----------
    panel : :class:`~timber_design_arch.elements.Panel`
    panel_type : :class:`~timber_design_populator.PanelType`
        The type *panel* is built as: where its core lies.
    partner : :class:`~timber_design_arch.elements.Panel`
        Only its envelope is used.
    inset : float, optional
        How far each stud moves from the partner's face into its footprint.

    Returns
    -------
    tuple[list[:class:`~compas.geometry.Point`], :class:`~compas.geometry.Vector`] or None
        A point on each stud line (at the core's mid-height) and the stud direction, in *panel*'s
        local frame; ``None`` when the type has no core or *partner* is parallel to *panel*.
    """
    core = root_slots(panel, panel_type).get(LayerRole.CORE)
    if core is None:
        return None
    to_local = panel.modeltransformation.inverse()
    outline = slice_outline(panel, core.start)
    z = (core.start + core.end) / 2.0
    center_plane = Plane([0, 0, z], [0, 0, 1])
    faces = [plane.transformed(to_local) for plane in partner.planes]
    traces = [intersection_plane_plane(face, center_plane) for face in faces]
    if any(trace is None for trace in traces):
        return None

    direction = Vector.from_start_end(*traces[0]).unitized()
    across = direction.cross(Vector(0, 0, 1))  # in the panel plane, perpendicular to the studs
    if dot_vectors(across, faces[0].normal) < 0:
        across = -across  # now points from the first face towards the second
    points = outline.points[:-1]
    center = Point(*[sum(p[i] for p in points) / len(points) for i in range(2)] + [z])
    positions = []
    for trace, inward in zip(traces, (across, -across)):
        closest = closest_point_on_line(center, trace)
        positions.append(Point(*(Vector(*closest) + inward * inset)))
    return positions, direction
