from __future__ import annotations

from compas.data import Data
from compas_timber.errors import FeatureApplicationError

from timber_design_arch.connections import PanelJoint


class PanelJointDetail(Data):
    """Base class of panel joint details: how a panel joint is built inside its two panels.

    A :class:`~timber_design_arch.connections.PanelJoint` only shapes the panel envelopes and
    creates an interface on each panel; it carries a detail in its ``detail`` and never reads it.
    Once the panels' :class:`~timber_design_populator.PanelType`\\ s are known (the populate
    stage, see :func:`add_panel_joint_details`), the detail does the cross-panel calculation with
    both panels and both types in view, and returns each panel's half as a
    :class:`~timber_design_populator.detail_sets.PanelJointDetailSet` in that panel's local frame.
    Each populator then builds its half without knowing the other panel.

    A detail is set on the joint, e.g. by a joint rule:
    ``TopologyRule(JointTopology.TOPO_EDGE_EDGE, PanelLButtJoint, detail=LGenericPanelJointDetail())``.

    Subclasses take their parameters as constructor arguments, return them from
    :attr:`__data__`, and implement :meth:`detail_sets`.  Each built-in detail lives in its own
    module of :mod:`timber_design_populator.panel_joint_details`.

    Attributes
    ----------
    SUPPORTED_JOINTS : tuple[type, ...]
        The panel joint classes this detail can build (subclasses included).
    """

    SUPPORTED_JOINTS = ()

    def __init__(self):
        # explicit, so a detail without parameters of its own offers none (CT: Panel Joint Detail reads this signature)
        super().__init__()

    @property
    def __data__(self):
        return {}

    def __repr__(self):
        return "{}()".format(type(self).__name__)

    def clone(self):
        """A fresh detail with the same parameters."""
        return type(self)(**self.__data__)

    def check_joint(self, joint):
        """Why this detail cannot build *joint*, or ``None`` if it can."""
        if self.SUPPORTED_JOINTS and not isinstance(joint, self.SUPPORTED_JOINTS):
            names = ", ".join(cls.__name__ for cls in self.SUPPORTED_JOINTS)
            return "{} builds {}, not {}.".format(type(self).__name__, names, type(joint).__name__)
        return None

    def detail_sets(self, joint, panel_type_a, panel_type_b):
        """Each panel's half of the detail.

        Parameters
        ----------
        joint : :class:`~timber_design_arch.connections.PanelJoint`
            With its envelope applied and its interfaces created.
        panel_type_a, panel_type_b : :class:`~timber_design_populator.PanelType`
            The types ``joint.panel_a`` and ``joint.panel_b`` are built as.

        Returns
        -------
        tuple[:class:`~timber_design_populator.detail_sets.PanelJointDetailSet`, :class:`~timber_design_populator.detail_sets.PanelJointDetailSet`]
            The detail sets for ``joint.interface_a`` and ``joint.interface_b``.
        """
        raise NotImplementedError


def add_panel_joint_details(model, panel_types):
    """Put each panel's half of its joints' details on its interfaces, as detail sets.

    Run it at the populate stage: after the panel joints have shaped the envelopes and created
    their interfaces (``add_extensions``, ``apply_edge_extensions``, ``add_features``), before
    populating.  A joint without a ``detail`` is left alone: its interfaces get no detail set
    and the layers fill the joint envelope.

    Parameters
    ----------
    model : :class:`~timber_design_arch.model.ArchModel`
    panel_types : dict[str, :class:`~timber_design_populator.PanelType`]
        The type of each panel, by panel guid (``str(panel.guid)``), e.g.
        ``{str(pop.panel.guid): pop.panel_type for pop in populators}``.

    Returns
    -------
    list[:class:`~compas_timber.errors.FeatureApplicationError`]
        One per joint whose detail was skipped, and why.
    """
    errors = []
    for joint in model.joints:
        if not isinstance(joint, PanelJoint) or joint.detail is None:
            continue
        problem = _cannot_detail(joint, panel_types)
        if problem:
            errors.append(FeatureApplicationError(None, None, "{}: {} Detail skipped.".format(joint, problem)))
            continue
        set_a, set_b = joint.detail.detail_sets(joint, panel_types[str(joint.panel_a.guid)], panel_types[str(joint.panel_b.guid)])
        joint.interface_a.detail_set = set_a
        joint.interface_b.detail_set = set_b
    return errors


def _cannot_detail(joint, panel_types):
    if not isinstance(joint.detail, PanelJointDetail):
        return "{!r} is not a panel joint detail.".format(joint.detail)
    problem = joint.detail.check_joint(joint)
    if problem:
        return problem
    if joint.interface_a is None or joint.interface_b is None:
        return "the joint has no interfaces; run its add_features() first."
    missing = [panel.name for panel in joint.panels if str(panel.guid) not in panel_types]
    if missing:
        return "no panel type for {} (each panel needs a populator).".format(", ".join(map(str, missing)))
    return None
