"""The populate stage of a model, as ``CT: Populate Model`` runs it."""

from __future__ import annotations

from archkit.connections import PanelJoint
from archkit.elements import Panel
from archkit.subdivision import subdivide_model
from compas.data import json_dumps
from compas.data import json_loads
from compas.tolerance import TOL

from timber_design_rules import DebugInfomation
from timber_design_rules import JointRuleSolver

from .panel_joint_details import add_panel_joint_details

#: The panel attribute that names a panel's buildup, and the one it had before.
BUILDUP_ATTRIBUTE = "buildup"
_OLD_BUILDUP_ATTRIBUTE = "panel_type"


def buildup_name(panel):
    """The name of *panel*'s buildup: ``panel.attributes["buildup"]`` (or the older ``"panel_type"``), or ``None``."""
    return panel.attributes.get(BUILDUP_ATTRIBUTE) or panel.attributes.get(_OLD_BUILDUP_ATTRIBUTE)


def populators_for_model(model, library=None, default=None):
    """A populator per panel of *model*, for the buildup its ``attributes["buildup"]`` names.

    This is how a model that only names its buildups, e.g. one from Revit, gets populated:
    the names are resolved in *library*.  Panels that were subdivided get none (their pieces do,
    if they name a buildup or inherit it through :func:`inherit_populators`).

    Parameters
    ----------
    model : :class:`~archkit.model.ArchModel`
    library : :class:`~timber_design_populator.Library`, optional
        Default: :func:`~timber_design_populator.default_library`.
    default : str or :class:`~timber_design_populator.Buildup`, optional
        For panels that name no buildup.  Default: they get no populator.

    Returns
    -------
    tuple[list[:class:`~timber_design_populator.PanelPopulator`], list[str]]
        The populators, and one message per panel that got none, and why.
    """
    from .library import default_library
    from .populator import PanelPopulator

    library = library or default_library()
    populators, messages = [], []
    for panel in model.panels:
        if panel.attributes.get("subdivided"):
            continue
        buildup = buildup_name(panel) or default
        if buildup is None:
            messages.append("Panel {!r} names no buildup; it is not populated.".format(panel.name))
            continue
        try:
            populators.append(PanelPopulator(panel, buildup, library=library))
        except (KeyError, ValueError) as e:
            messages.append("Panel {!r}: {}".format(panel.name, e.args[0] if e.args else e))
    return populators, messages


def inherit_populators(model, populators):
    """*populators*, with each one whose panel was subdivided replaced by one per piece, with the same buildup.

    A subdivided panel stays in the model as the group of its pieces, which are its children (see
    :func:`archkit.subdivision.subdivide_model`), so populators can be made for the full-size panels. A piece also
    knows the panel it was divided from by its ``divided_from`` attribute, which finds the pieces of a panel that is
    no longer in the model.
    """
    panels = {str(panel.guid): panel for panel in model.panels}
    result = []
    for pop in populators:
        guid = str(pop.panel_guid)
        panel = panels.get(guid)
        if panel is not None and not panel.attributes.get("subdivided"):
            result.append(pop)
            continue
        if panel is not None:
            pieces = [child for child in panel.children if isinstance(child, Panel)]
        else:
            pieces = [p for p in model.panels if p.attributes.get("divided_from") == guid]
        result.extend(type(pop)(piece, pop.buildup, library=pop._library) for piece in pieces)
    return result


def subdivide_and_join(model, subdivision_rules, joint_rules, max_distance=None, copy=True):
    """Subdivide the panels of a joined model and join the pieces, as ``CT: Subdivide Model`` runs it.

    1. Copy *model* (unless *copy* is off) and find its joint candidates again: they are not serialized.
    2. :func:`archkit.subdivision.subdivide_model`: each panel a rule matches loses its joints and becomes the group of
       its pieces, which inherit its candidates; the pieces are spliced.
    3. Apply *joint_rules* to the candidates of the pairs that have no joint yet: the pieces, the new elements (e.g.
       beams) and their partners. The joints the model came with stay.
    4. Process the joinery.

    Parameters
    ----------
    model : :class:`~archkit.model.ArchModel`
        The model, joined (e.g. by ``CT: Model``).
    subdivision_rules : list[:class:`~archkit.subdivision.SubdivisionRule`]
    joint_rules : list
        The joint rules, e.g. the ones the model was joined with.
    max_distance : float, optional
        As for ``CT: Model``.
    copy : bool, optional
        Work on a copy of *model*. Default ``True``.

    Returns
    -------
    tuple[:class:`~archkit.model.ArchModel`, :class:`~timber_design_rules.DebugInfomation`, list[str]]
        The model, the errors met, and the subdivision's messages.
    """
    debug_info = DebugInfomation()
    subdivision_rules = [r for r in subdivision_rules or [] if r is not None]
    joint_rules = [r for r in joint_rules or [] if r is not None]
    if copy:
        model = json_loads(json_dumps(model))
    if not subdivision_rules:
        return model, debug_info, []
    solver = JointRuleSolver(joint_rules, max_distance=max_distance or TOL.absolute)
    model.compute_topologies(max_distance=solver.max_rule_distance)
    handled, messages = subdivide_model(model, subdivision_rules, max_distance=solver.max_rule_distance)
    for candidate in list(model.joint_candidates):
        element_a, element_b = candidate.elements
        if any(element_b in joint.elements for joint in model.get_joints_for_element(element_a)):
            model.remove_joint_candidate(candidate)
    if joint_rules:
        joint_errors, _ = solver.apply_rules_to_model(model, handled_pairs=handled, recompute=False)
        debug_info.add_joint_error(joint_errors)
    debug_info.add_joint_error(model.process_joinery())
    return model, debug_info, messages


def populate_model(model, populators, copy=True, library=None, joint_rules=None):
    """Populate the panels of *model* with their populators, after restoring the model's joints.

    1. Copy *model* (unless *copy* is off) and bind each populator to the copy's panel, which
       gives it its buildup's layers.
    2. Re-run the joints, whose extensions and interfaces (on panels) and joinery features (on
       beams) are not serialized: the panel joints first (extensions, edge extensions, interfaces),
       then every other joint, e.g. the beam-to-panel joints, which cut the columns and put their
       footprints on the slabs.
    3. Resolve every joint's detail into detail sets on the interfaces, now that the buildups
       are known (:func:`~timber_design_populator.add_panel_joint_details`).
    4. Populate, join, process and merge each panel.

    Parameters
    ----------
    model : :class:`~archkit.model.ArchModel`
        The model, with its joints created (e.g. by ``CT: Model``).
    populators : list[:class:`~timber_design_populator.PanelPopulator`]
        One per panel to populate.  A populator of a panel that was subdivided populates each of its pieces.
    copy : bool, optional
        Work on a copy of *model*, so it can be populated again.  Default ``True``.
    library, joint_rules : optional
        See :func:`~timber_design_populator.add_panel_joint_details`.

    Returns
    -------
    tuple[:class:`~archkit.model.ArchModel`, :class:`~timber_design_rules.DebugInfomation`]
        The populated model and the errors met on the way.
    """
    debug_info = DebugInfomation()
    if copy:
        model = json_loads(json_dumps(model))
    populators = inherit_populators(model, [pop for pop in populators if pop is not None])
    for pop in populators:
        pop.update_panel_from_model(model)

    panel_joints = [joint for joint in model.joints if isinstance(joint, PanelJoint)]
    for joint in panel_joints:
        joint.add_extensions()
    for panel in model.panels:
        panel.apply_edge_extensions()
    for joint in panel_joints:
        joint.add_features()
    other_joints = [joint for joint in model.joints if not isinstance(joint, PanelJoint)]
    if other_joints:
        debug_info.add_joint_error(model.process_joinery(other_joints))

    buildups = {str(pop.panel.guid): pop.buildup for pop in populators}
    debug_info.add_feature_error(add_panel_joint_details(model, buildups, library=library, joint_rules=joint_rules))

    for pop in populators:
        pop.populate_elements()
        pop.join_elements()
        pop.process_joinery()
        pop.merge_with_model(model)
        debug_info.add_joint_error(pop.debug_info.joint_errors)
        debug_info.add_feature_error(pop.debug_info.feature_errors)
    return model, debug_info
