from __future__ import annotations

from .panel_joint_detail_set import PanelJointDetailSet


class SplicePanelJointDetailSet(PanelJointDetailSet):
    """One panel's half of a :class:`~timber_design_populator.panel_joint_details.SplicePanelJointDetail`.

    Created by the detail, not by you: where each of this panel's layers ends at the splice.  See
    :class:`PanelJointDetailSet`.
    """
