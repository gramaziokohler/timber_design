"""Rules that pick a panel joint's detail by the buildups of its panels and its topology."""

from __future__ import annotations

from compas.data import Data
from compas_joining.connections import JointTopology

ANY = "*"


def topology_name(topology):
    """The short name of a joint topology: ``JointTopology.TOPO_EDGE_FACE`` (or ``"TOPO_EDGE_FACE"``) -> ``"EDGE_FACE"``."""
    if topology is None:
        return None
    if not isinstance(topology, str):
        topology = JointTopology.get_name(topology)
    return topology[5:] if topology.startswith("TOPO_") else topology


class JointDetailRule(Data):
    """One rule of :class:`JointDetailRules`: the joint detail for two panels and a topology.

    A side matches a panel by its buildup's name or category (``"wall"``, ``"floor"``, ...), or
    any panel with ``"*"``.  The rule matches a joint either way round.

    Parameters
    ----------
    a, b : str, optional
        A buildup name or a category.  Default ``"*"``.
    detail : str
        The name of a ``joint_detail`` library entry.
    topology : str, optional
        A joint topology, e.g. ``"EDGE_EDGE"`` (L), ``"EDGE_FACE"`` (T); ``"*"`` (the default) for any.
    joint_type : str, optional
        A joint class name, e.g. ``"PanelSpliceJoint"``; ``"*"`` (the default) for any.
    """

    @property
    def __data__(self):
        return {"a": self.a, "b": self.b, "detail": self.detail, "topology": self.topology, "joint_type": self.joint_type}

    def __init__(self, a=ANY, b=ANY, detail=None, topology=ANY, joint_type=ANY):
        super().__init__()
        if not detail:
            raise ValueError("A joint detail rule needs a detail name.")
        self.a = a or ANY
        self.b = b or ANY
        self.detail = detail
        self.topology = topology_name(topology) or ANY
        self.joint_type = joint_type or ANY

    def __repr__(self):
        return "JointDetailRule({!r}, {!r} -> {!r}, topology={!r}, joint_type={!r})".format(self.a, self.b, self.detail, self.topology, self.joint_type)

    def score(self, joint, buildup_a, buildup_b):
        """How specifically this rule matches the joint (higher is more specific), or ``None`` if it does not."""
        if self.topology != ANY and self.topology != topology_name(getattr(joint, "topology", None)):
            return None
        if self.joint_type != ANY and not any(cls.__name__ == self.joint_type for cls in type(joint).__mro__):
            return None
        best = None
        for first, second in ((buildup_a, buildup_b), (buildup_b, buildup_a)):
            sa, sb = _side_score(self.a, first), _side_score(self.b, second)
            if sa is None or sb is None:
                continue
            score = sa + sb + (self.topology != ANY) + (self.joint_type != ANY)
            best = score if best is None else max(best, score)
        return best


def _side_score(pattern, buildup):
    if pattern == ANY:
        return 0
    if buildup is None:
        return None
    if pattern == getattr(buildup, "name", None):
        return 4
    if pattern == getattr(buildup, "category", None):
        return 2
    return None


class JointDetailRules(Data):
    """A table of :class:`JointDetailRule`\\ s: which joint detail a panel joint gets when it has none.

    The most specific matching rule wins: a buildup name counts more than a category, a category
    more than ``"*"``, and a given topology or joint type more than none.  Between equally
    specific rules the first wins.

    Parameters
    ----------
    rules : list[:class:`JointDetailRule`], optional
    name : str, optional
    """

    @property
    def __data__(self):
        return {"rules": self.rules, "name": self.name}

    def __init__(self, rules=None, name=None):
        super().__init__(name=name)
        self.rules = list(rules or [])

    def __repr__(self):
        return "JointDetailRules({!r}, {} rules)".format(self.name, len(self.rules))

    def detail_for(self, joint, buildup_a, buildup_b):
        """The detail name of the most specific rule that matches *joint*, or ``None``.

        Parameters
        ----------
        joint : :class:`~archkit.connections.PanelJoint`
        buildup_a, buildup_b : :class:`~timber_design_populator.Buildup` or None
            The buildups of ``joint.panel_a`` and ``joint.panel_b``.

        Returns
        -------
        str or None
        """
        best, best_score = None, None
        for rule in self.rules:
            score = rule.score(joint, buildup_a, buildup_b)
            if score is not None and (best_score is None or score > best_score):
                best, best_score = rule, score
        return best.detail if best else None
