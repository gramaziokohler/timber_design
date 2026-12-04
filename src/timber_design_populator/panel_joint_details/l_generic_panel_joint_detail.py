from __future__ import annotations

from typing import Optional

from timber_design_arch.connections import PanelLButtJoint
from timber_design_populator.detail_sets.l_generic_panel_joint_detail_set import LGenericPanelJointDetailSet

from .panel_joint_detail import PanelJointDetail
from .panel_joint_geometry import backing_stud_lines
from .panel_joint_geometry import layer_stagger


class LGenericPanelJointDetail(PanelJointDetail):
    """A generic detail for an L-butt corner (:class:`~timber_design_arch.connections.PanelLButtJoint`).

    Gives each panel's interface an
    :class:`~timber_design_populator.detail_sets.LGenericPanelJointDetailSet`: the layer stagger
    at its edge and, on the cross panel, the backing studs under the inside corner.

    Parameters
    ----------
    stagger_layers : bool, optional
        Stagger the exterior, core and interior layers at the corner: the main panel's core butts
        against the cross panel's core, while the cladding layers wrap the corner.  Both panel
        types need all three role layers.  Default ``True``.
    backing_studs : bool, optional
        Add a backing stud to the cross panel under the inside corner.  Default ``False``.
    backing_stud_width : float, optional
        Unset: the populator's ``standard_beam_width``.
    backing_stud_inset : float, optional
        How far each backing stud moves from the main panel's face into its footprint.
    """

    SUPPORTED_JOINTS = (PanelLButtJoint,)

    def __init__(self, stagger_layers: bool = True, backing_studs: bool = False, backing_stud_width: Optional[float] = None, backing_stud_inset: float = 0.0):
        super().__init__()
        self.stagger_layers = stagger_layers
        self.backing_studs = backing_studs
        self.backing_stud_width = backing_stud_width
        self.backing_stud_inset = backing_stud_inset

    @property
    def __data__(self):
        return {
            "stagger_layers": self.stagger_layers,
            "backing_studs": self.backing_studs,
            "backing_stud_width": self.backing_stud_width,
            "backing_stud_inset": self.backing_stud_inset,
        }

    def detail_sets(self, joint, panel_type_a, panel_type_b):
        types = {str(joint.panel_a.guid): panel_type_a, str(joint.panel_b.guid): panel_type_b}
        main, cross = joint.main_panel, joint.cross_panel
        main_type, cross_type = types[str(main.guid)], types[str(cross.guid)]
        result = []
        for interface, panel, panel_type, partner, partner_type, is_main in (
            (joint.interface_a, main, main_type, cross, cross_type, True),
            (joint.interface_b, cross, cross_type, main, main_type, False),
        ):
            extensions, messages = layer_stagger(panel, panel_type, partner, partner_type, interface.edge_index, is_main) if self.stagger_layers else ([], [])
            positions, direction = [], None
            if self.backing_studs and not is_main:
                lines = backing_stud_lines(panel, panel_type, partner, self.backing_stud_inset)
                if lines is not None:
                    positions, direction = lines
            result.append(
                LGenericPanelJointDetailSet(
                    edge_index=interface.edge_index,
                    extensions=extensions,
                    backing_positions=positions,
                    backing_direction=direction,
                    backing_stud_width=self.backing_stud_width,
                    messages=messages,
                )
            )
        return tuple(result)
