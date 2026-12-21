from __future__ import annotations

from archkit.connections import PanelSpliceJoint
from archkit.elements import LayerRole
from compas.geometry import Plane
from compas.geometry import Point
from compas.geometry import Vector

from timber_design_populator.detail_sets.splice_panel_joint_detail_set import SplicePanelJointDetailSet

from .panel_joint_detail import PanelJointDetail
from .panel_joint_geometry import STAGGER_ROLES
from .panel_joint_geometry import root_slots


class SplicePanelJointDetail(PanelJointDetail):
    """Where each layer is divided at a :class:`~archkit.connections.PanelSpliceJoint` between two coplanar panels.

    The panel envelopes meet on the splice plane; each role layer of both panels is divided on its own plane,
    parallel to it at the layer's offset.  The same plane ends the layer on both sides, so the layers meet without
    a gap or an overlap.  With the defaults it is a stepped joint: the cores butt on the splice plane, the exterior
    layer laps one way and the interior layer the other, so the sheathing covers the core joint on both faces and
    the panels can still be set one after the other.

    The offsets are measured along the *splice direction*: the splice plane's normal, turned to point along world
    +X (or +Y, or +Z, for a splice perpendicular to X).  It does not depend on which panel is the joint's panel_a,
    so every splice of a divided floor steps the same way, as the panels are laid in one sequence, and two joints
    on the same edge of a panel (its neighbours meeting it side by side) divide its layers in the same place.

    Parameters
    ----------
    exterior_offset, core_offset, interior_offset : float, optional
        How far the layer's division lies from the splice plane, along the splice direction: positive, the layer
        of the panel behind (towards -X) laps onto the one in front; negative, the other way; ``0``, on the splice
        plane.
    """

    SUPPORTED_JOINTS = (PanelSpliceJoint,)

    def __init__(self, exterior_offset: float = 100.0, core_offset: float = 0.0, interior_offset: float = -100.0):
        super().__init__()
        self.exterior_offset = exterior_offset
        self.core_offset = core_offset
        self.interior_offset = interior_offset

    @property
    def __data__(self):
        return {"exterior_offset": self.exterior_offset, "core_offset": self.core_offset, "interior_offset": self.interior_offset}

    def offset(self, role):
        """The offset of the role layer's division, along the splice direction."""
        return {LayerRole.EXTERIOR: self.exterior_offset, LayerRole.CORE: self.core_offset, LayerRole.INTERIOR: self.interior_offset}[role]

    @staticmethod
    def splice_direction(joint):
        """The splice plane's normal, turned to point along world +X, else +Y, else +Z."""
        normal = Vector(*joint.splice_plane.normal).unitized()
        for component in normal:
            if abs(component) > 1e-6:
                return normal if component > 0 else -normal
        return normal

    def detail_sets(self, joint, panel_type_a, panel_type_b):
        point = joint.splice_plane.point
        direction = self.splice_direction(joint)
        slots_a = root_slots(joint.panel_a, panel_type_a)
        slots_b = root_slots(joint.panel_b, panel_type_b)
        result = []
        for interface, panel, slots, partner_slots in (
            (joint.interface_a, joint.panel_a, slots_a, slots_b),
            (joint.interface_b, joint.panel_b, slots_b, slots_a),
        ):
            to_local = panel.modeltransformation.inverse()
            extensions, messages = [], []
            for role in STAGGER_ROLES:
                slot = slots.get(role)
                if slot is None:
                    continue  # the panel has no such layer: nothing to divide
                if partner_slots.get(role) is None:
                    messages.append("the other panel's type has no {} layer.".format(role.value))
                origin = Point(*(point + direction * self.offset(role)))
                extensions.append({"layer_path": tuple(slot.layer_path), "plane": Plane(origin, direction).transformed(to_local)})
            result.append(SplicePanelJointDetailSet(edge_index=interface.edge_index, extensions=extensions, messages=messages))
        return tuple(result)
