"""The built-in library entries: factories of the shipped buildups, feature details, joint details and joint detail rules."""

from __future__ import annotations

from .joint_detail_rules import JointDetailRule
from .joint_detail_rules import JointDetailRules
from .library import BUILDUP
from .library import BUILTIN
from .library import FEATURE_DETAIL
from .library import JOINT_DETAIL
from .library import JOINT_RULES
from .library import _Record


def generic_joint_rules(**kwargs):
    """The generic joint details for every buildup: ``l_generic`` for L butt joints, ``t_generic`` for T butt joints, ``splice`` for splices."""
    return JointDetailRules(
        [
            JointDetailRule(detail="l_generic", joint_type="PanelLButtJoint"),
            JointDetailRule(detail="t_generic", joint_type="PanelTButtJoint"),
            JointDetailRule(detail="splice", joint_type="PanelSpliceJoint"),
        ],
        name="generic",
    )


def builtin_records():
    """One record per built-in entry; each makes a fresh item, with keyword arguments for its factory."""
    from timber_design_populator import detail_sets as ds
    from timber_design_populator import panel_joint_details as pjd
    from timber_design_populator.buildups.builtin import BUILDUPS

    records = []
    for name, factory in sorted(BUILDUPS.items()):
        records.append(_Record(name, BUILDUP, BUILTIN, factory=factory, description=_first_line(factory)))

    feature_details = {
        "framed_opening": ds.FramedOpeningDetailSet,
        "framed_penetration": ds.FramedPenetrationDetailSet,
        "framed_niche": ds.FramedNicheDetailSet,
        "linear_service": ds.LinearServiceDetailSet,
        "cut_through": ds.CutThroughDetailSet,
        "column_bearing": ds.ColumnBearingDetailSet,
        "column_joist": ds.ColumnJoistDetailSet,
        "column_penetration": ds.ColumnPenetrationDetailSet,
    }
    for name, cls in feature_details.items():
        records.append(_Record(name, FEATURE_DETAIL, BUILTIN, factory=cls, description=_first_line(cls)))

    joint_details = {
        "l_generic": pjd.LGenericPanelJointDetail,
        "t_generic": pjd.TGenericPanelJointDetail,
        "splice": pjd.SplicePanelJointDetail,
        "column_slab": pjd.ColumnSlabDetail,
        "column_joist": pjd.ColumnJoistDetail,
    }
    for name, cls in joint_details.items():
        records.append(_Record(name, JOINT_DETAIL, BUILTIN, factory=cls, description=_first_line(cls)))

    records.append(_Record("generic", JOINT_RULES, BUILTIN, factory=generic_joint_rules, description=_first_line(generic_joint_rules)))
    return records


def _first_line(obj):
    doc = (obj.__doc__ or "").strip()
    return doc.splitlines()[0] if doc else ""
