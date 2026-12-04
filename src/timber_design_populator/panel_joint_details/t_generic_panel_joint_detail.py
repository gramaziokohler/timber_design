from __future__ import annotations

from typing import Optional

from timber_design_arch.connections import PanelTButtJoint
from timber_design_populator.detail_sets.t_generic_panel_joint_detail_set import TGenericPanelJointDetailSet

from .panel_joint_detail import PanelJointDetail
from .panel_joint_geometry import backing_stud_lines


class TGenericPanelJointDetail(PanelJointDetail):
    """A generic detail for a T-butt junction (:class:`~timber_design_arch.connections.PanelTButtJoint`).

    Gives each panel's interface a
    :class:`~timber_design_populator.detail_sets.TGenericPanelJointDetailSet`: on the cross panel
    (the one whose face the main panel's edge lands on), the backing studs under both inside
    corners.

    Parameters
    ----------
    backing_studs : bool, optional
        Add backing studs to the cross panel under both inside corners.  Default ``False``.
    backing_stud_width : float, optional
        Unset: the populator's ``standard_beam_width``.
    backing_stud_inset : float, optional
        How far each backing stud moves from the main panel's face into its footprint.
    """

    SUPPORTED_JOINTS = (PanelTButtJoint,)

    def __init__(self, backing_studs: bool = False, backing_stud_width: Optional[float] = None, backing_stud_inset: float = 0.0):
        super().__init__()
        self.backing_studs = backing_studs
        self.backing_stud_width = backing_stud_width
        self.backing_stud_inset = backing_stud_inset

    @property
    def __data__(self):
        return {
            "backing_studs": self.backing_studs,
            "backing_stud_width": self.backing_stud_width,
            "backing_stud_inset": self.backing_stud_inset,
        }

    def detail_sets(self, joint, panel_type_a, panel_type_b):
        # panel_a is the main panel, panel_b the cross panel (PanelTButtJoint)
        set_a = TGenericPanelJointDetailSet(edge_index=joint.interface_a.edge_index)
        positions, direction = [], None
        if self.backing_studs:
            lines = backing_stud_lines(joint.cross_panel, panel_type_b, joint.main_panel, self.backing_stud_inset)
            if lines is not None:
                positions, direction = lines
        set_b = TGenericPanelJointDetailSet(
            edge_index=joint.interface_b.edge_index,
            backing_positions=positions,
            backing_direction=direction,
            backing_stud_width=self.backing_stud_width,
        )
        return set_a, set_b
