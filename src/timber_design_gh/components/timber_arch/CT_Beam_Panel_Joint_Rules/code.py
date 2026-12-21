# r: timber_design>=0.3.1
# flake8: noqa
"""Topology rules joining beams (e.g. columns) to panels (e.g. floor slabs)."""

import Grasshopper
from compas_joining.connections import JointTopology

from timber_design_populator import BeamPanelBearingJoint
from timber_design_populator import BeamPanelButtJoint
from timber_design_populator import BeamPanelThroughJoint
from timber_design_populator import BeamColumnButtJoint
from timber_design_rules import TopologyRule


class BeamPanelJointRules(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, max_distance, end_detail, through_detail, end_joints: bool, through_joints: bool, bearing_joints: bool, column_beam_joints: bool):
        end_joints = True if end_joints is None else end_joints
        through_joints = True if through_joints is None else through_joints
        bearing_joints = True if bearing_joints is None else bearing_joints
        column_beam_joints = True if column_beam_joints is None else column_beam_joints
        kwargs = {"max_distance": max_distance} if max_distance else {}
        rules = []
        if end_joints:
            rules.append(TopologyRule(JointTopology.TOPO_END_FACE, BeamPanelButtJoint, detail=end_detail, **kwargs))
        if through_joints:
            rules.append(TopologyRule(JointTopology.TOPO_THROUGH_FACE, BeamPanelThroughJoint, detail=through_detail, **kwargs))
        if bearing_joints:
            rules.append(TopologyRule(JointTopology.TOPO_FACE_FACE, BeamPanelBearingJoint, **kwargs))
        if column_beam_joints:
            rules.append(TopologyRule(JointTopology.TOPO_T, BeamColumnButtJoint, **kwargs))
        names = [rule.joint_type.__name__ + (" + detail" if rule.kwargs.get("detail") is not None else "") for rule in rules]
        ghenv.Component.Message = "\n".join(names) if names else "no rules"
        return rules
