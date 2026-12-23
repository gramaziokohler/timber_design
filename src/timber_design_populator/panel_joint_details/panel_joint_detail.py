from __future__ import annotations

from archkit.connections import PanelJoint
from compas.data import Data
from compas_timber.errors import FeatureApplicationError


class PanelJointDetail(Data):
    """Base class of panel joint details: how a panel joint is built inside its two panels.

    A :class:`~archkit.connections.PanelJoint` only shapes the panel envelopes and
    creates an interface on each panel; it carries a detail in its ``detail`` and never reads it.
    Once the panels' :class:`~timber_design_populator.Buildup`\\ s are known (the populate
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

    def detail_sets(self, joint, buildup_a, buildup_b):
        """Each panel's half of the detail.

        Parameters
        ----------
        joint : :class:`~archkit.connections.PanelJoint`
            With its envelope applied and its interfaces created.
        buildup_a, buildup_b : :class:`~timber_design_populator.Buildup`
            The types ``joint.panel_a`` and ``joint.panel_b`` are built as.

        Returns
        -------
        tuple[:class:`~timber_design_populator.detail_sets.PanelJointDetailSet`, :class:`~timber_design_populator.detail_sets.PanelJointDetailSet`]
            The detail sets for ``joint.interface_a`` and ``joint.interface_b``.
        """
        raise NotImplementedError


def add_panel_joint_details(model, buildups, library=None, joint_rules=None):
    """Put each panel's half of its joints' details on its interfaces, as detail sets.

    Run it at the populate stage: after the joints have shaped the envelopes and created their
    interfaces (``add_extensions``, ``apply_edge_extensions``, ``add_features``), before
    populating.  A joint without a ``detail`` is left alone: its interfaces get no detail set
    and the layers fill the joint envelope.

    Beam-to-panel joints (:class:`~timber_design_populator.BeamPanelJoint`) get one detail set, on
    their panel's interface.  Beams meeting a panel at the same place from either side (a column
    under a slab and one on it) share one: only the first of them gets its detail built.

    Parameters
    ----------
    model : :class:`~archkit.model.ArchModel`
    buildups : dict[str, :class:`~timber_design_populator.Buildup`]
        The type of each panel, by panel guid (``str(panel.guid)``), e.g.
        ``{str(pop.panel.guid): pop.buildup for pop in populators}``.
    library : :class:`~timber_design_populator.Library`, optional
        Resolves a joint's ``detail`` given by name (a ``joint_detail`` entry), and *joint_rules*
        given by name.  Default: :func:`~timber_design_populator.default_library`.  The joint keeps
        the name, so the model still refers to the library entry.
    joint_rules : :class:`~timber_design_populator.JointDetailRules` or str, optional
        Picks the detail of a panel joint that has none, by the buildups of its panels and its
        topology (e.g. ``"generic"``).  Default: none, such joints get no detail.

    Returns
    -------
    list[:class:`~compas_timber.errors.FeatureApplicationError`]
        One per joint whose detail was skipped, and why.
    """
    from timber_design_populator.beam_panel_joints import BeamPanelJoint

    errors = []
    resolver = _DetailResolver(library, joint_rules, errors)
    detailed_footprints = {}  # panel guid -> centres of the beam footprints already detailed, panel-local
    for joint in model.joints:
        if isinstance(joint, BeamPanelJoint):
            _add_beam_panel_detail(joint, resolver.detail(joint, joint.detail), buildups, detailed_footprints, errors)
            continue
        if not isinstance(joint, PanelJoint):
            continue
        detail = joint.detail
        if detail is None:
            detail = resolver.rule_detail(joint, buildups.get(str(joint.panel_a.guid)), buildups.get(str(joint.panel_b.guid)))
        detail = resolver.detail(joint, detail)
        if detail is None:
            continue
        problem = _cannot_detail(joint, detail, buildups)
        if problem:
            errors.append(FeatureApplicationError(None, None, "{}: {} Detail skipped.".format(joint, problem)))
            continue
        set_a, set_b = detail.detail_sets(joint, buildups[str(joint.panel_a.guid)], buildups[str(joint.panel_b.guid)])
        joint.interface_a.detail_set = set_a
        joint.interface_b.detail_set = set_b
    return errors


SHARED_FOOTPRINT_TOLERANCE = 1.0  # beam footprints closer than this (model units) on one panel share a detail


class _DetailResolver(object):
    """Resolves joint detail names and picks details by joint detail rules, for :func:`add_panel_joint_details`."""

    def __init__(self, library, joint_rules, errors):
        self._library = library
        self.errors = errors
        self.rules = None
        if joint_rules is not None:
            try:
                self.rules = self.library.resolve(joint_rules, "joint_rules")
            except KeyError as e:
                errors.append(FeatureApplicationError(None, None, "{} Joints without a detail get none.".format(e.args[0])))

    @property
    def library(self):
        if self._library is None:
            from timber_design_populator.library import default_library

            self._library = default_library()
        return self._library

    def rule_detail(self, joint, buildup_a, buildup_b):
        if self.rules is None:
            return None
        return self.rules.detail_for(joint, buildup_a, buildup_b)

    def detail(self, joint, detail):
        if not isinstance(detail, str):
            return detail
        try:
            return self.library.get(detail, "joint_detail")
        except KeyError as e:
            self.errors.append(FeatureApplicationError(None, None, "{}: {} Detail skipped.".format(joint, e.args[0])))
            return None


def _add_beam_panel_detail(joint, detail, buildups, detailed_footprints, errors):
    if detail is None:
        return
    problem = _cannot_detail_beam_joint(joint, detail, buildups)
    if problem:
        errors.append(FeatureApplicationError(None, None, "{}: {} Detail skipped.".format(joint, problem)))
        return
    panel_guid = str(joint.panel.guid)
    center = joint.interface.center
    done = detailed_footprints.setdefault(panel_guid, [])
    if any(abs(center[0] - other[0]) <= SHARED_FOOTPRINT_TOLERANCE and abs(center[1] - other[1]) <= SHARED_FOOTPRINT_TOLERANCE for other in done):
        return
    joint.interface.detail_set = detail.panel_detail_set(joint, buildups[panel_guid])
    done.append(center)


def _cannot_detail_beam_joint(joint, detail, buildups):
    if not hasattr(detail, "panel_detail_set"):
        return "{!r} is not a beam-to-panel joint detail.".format(detail)
    problem = detail.check_joint(joint)
    if problem:
        return problem
    if joint.interface is None:
        return "the joint has no interface; run its add_features() first."
    if str(joint.panel.guid) not in buildups:
        return "no buildup for {} (the panel needs a populator).".format(joint.panel.name)
    return None


def _cannot_detail(joint, detail, buildups):
    if not isinstance(detail, PanelJointDetail):
        return "{!r} is not a panel joint detail.".format(detail)
    problem = detail.check_joint(joint)
    if problem:
        return problem
    if joint.interface_a is None or joint.interface_b is None:
        return "the joint has no interfaces; run its add_features() first."
    missing = [panel.name for panel in joint.panels if str(panel.guid) not in buildups]
    if missing:
        return "no buildup for {} (each panel needs a populator).".format(", ".join(map(str, missing)))
    return None
