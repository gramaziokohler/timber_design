"""Panel joint details: how a panel joint is built inside its two panels.

Every class is exported here: compas serializes a detail (on its joint) as
``timber_design_populator.panel_joint_details/<ClassName>`` and looks the class up in this package.
"""

from .panel_joint_detail import PanelJointDetail
from .panel_joint_detail import add_panel_joint_details
from .l_generic_panel_joint_detail import LGenericPanelJointDetail
from .t_generic_panel_joint_detail import TGenericPanelJointDetail

__all__ = [
    "PanelJointDetail",
    "add_panel_joint_details",
    "LGenericPanelJointDetail",
    "TGenericPanelJointDetail",
]
