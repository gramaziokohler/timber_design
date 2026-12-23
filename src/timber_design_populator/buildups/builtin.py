"""Built-in buildups, and reading and writing buildups as JSON files."""

from __future__ import annotations

import os

from archkit.elements import LayerDefinition
from archkit.elements import LayerRole
from archkit.elements import LayerStructure
from archkit.elements import PanelType
from archkit.panel_features import LinearService
from archkit.panel_features import MEPPenetration
from archkit.panel_features import Niche
from archkit.panel_features import Opening
from compas.data import json_dump
from compas.data import json_load

from timber_design_populator.detail_sets import FramedNicheDetailSet
from timber_design_populator.detail_sets import FramedOpeningDetailSet
from timber_design_populator.detail_sets import FramedPenetrationDetailSet
from timber_design_populator.detail_sets import LinearServiceDetailSet
from timber_design_populator.populator_agents.edge_agent import EdgeAgent
from timber_design_populator.populator_agents.plate_agent import PlateAgent
from timber_design_populator.populator_agents.stud_agent import StudAgent

from . import dataholz
from .buildup import Buildup


def framed_detail_sets():
    """The detail sets of a framed panel: framed openings, penetrations and niches, and linear services.

    Returns
    -------
    dict[type, :class:`~timber_design_populator.DetailAgentSet`]
    """
    return {
        Opening: FramedOpeningDetailSet(),
        MEPPenetration: FramedPenetrationDetailSet(),
        Niche: FramedNicheDetailSet(),
        LinearService: LinearServiceDetailSet(),
    }


def stud_wall_type(
    layer_structure=None,
    name="stud_wall",
    standard_beam_width=None,
    stud_spacing=None,
    stud_width=None,
    edge_stud_width=None,
    top_plate_beam_width=None,
    bottom_plate_beam_width=None,
    standard_beam_width_increment=None,
    joint_rule_overrides=None,
    default_detail_sets=None,
    max_distance=None,
    exterior_sheeting_thickness=None,
    interior_sheeting_thickness=None,
    category=PanelType.WALL,
):
    """A generic stud wall for any cross-section with a core: framing in the core, one plate on each other role layer.

    The cross-section is *layer_structure*, or else built from the sheeting thicknesses (see
    :func:`stud_wall_layers`).  The exterior and interior role layers, when it has them, each get a
    :class:`~timber_design_populator.PlateAgent`; the core gets an
    :class:`~timber_design_populator.EdgeAgent` and a :class:`~timber_design_populator.StudAgent`.
    Features are built with :func:`framed_detail_sets`.  This is what
    :func:`~timber_design_populator.stud_panel` builds.

    Parameters
    ----------
    layer_structure : :class:`~archkit.elements.LayerStructure`, optional
        The cross-section.  Default: :func:`stud_wall_layers` of the sheeting thicknesses.
    name : str, optional
    standard_beam_width, stud_spacing, stud_width, edge_stud_width, top_plate_beam_width, bottom_plate_beam_width, standard_beam_width_increment, joint_rule_overrides, default_detail_sets, max_distance : optional
        See :func:`~timber_design_populator.stud_panel`.  ``stud_spacing=0``: no studs.
    exterior_sheeting_thickness, interior_sheeting_thickness : float, optional
        Without *layer_structure*: the thicknesses of the exterior and interior sheeting layers.
        Not allowed with *layer_structure*.
    category : str, optional
        See :class:`Buildup`.  Default ``"wall"``.

    Returns
    -------
    :class:`Buildup`
    """
    if layer_structure is None:
        layer_structure = stud_wall_layers(exterior_sheeting_thickness, interior_sheeting_thickness)
    elif exterior_sheeting_thickness or interior_sheeting_thickness:
        raise ValueError("Give a stud wall either a layer structure or sheeting thicknesses, not both.")
    core = layer_structure.get_path_for_role(LayerRole.CORE)
    if core is None:
        raise ValueError("A stud wall needs a core layer to frame.")
    agents = []
    for role in (LayerRole.EXTERIOR, LayerRole.INTERIOR):
        path = layer_structure.get_path_for_role(role)
        if path is not None:
            agents.append(PlateAgent(tuple(path)))
    agents.append(
        EdgeAgent(
            tuple(core),
            standard_beam_width_increment=standard_beam_width_increment,
            edge_stud_width=edge_stud_width,
            top_plate_beam_width=top_plate_beam_width,
            bottom_plate_beam_width=bottom_plate_beam_width,
        )
    )
    if stud_spacing is None or stud_spacing:
        agents.append(StudAgent(tuple(core), stud_width=stud_width, stud_spacing=stud_spacing))
    detail_sets = framed_detail_sets()
    detail_sets.update(default_detail_sets or {})
    return Buildup(
        name,
        layer_structure,
        agents=agents,
        default_detail_sets=detail_sets,
        standard_beam_width=standard_beam_width,
        joint_rule_overrides=joint_rule_overrides,
        max_distance=max_distance,
        category=category,
    )


def stud_wall_layers(exterior_sheeting_thickness=None, interior_sheeting_thickness=None, core_material=None, sheeting_material=None):
    """The cross-section of a sheeted stud wall: exterior sheeting, a core that fills the rest, interior sheeting.

    Parameters
    ----------
    exterior_sheeting_thickness, interior_sheeting_thickness : float, optional
        Unset or 0: no sheeting on that side.
    core_material, sheeting_material : str, optional

    Returns
    -------
    :class:`~archkit.elements.LayerStructure`
        Exterior first.  The core has no fixed thickness, so the wall fits any panel thicker
        than its sheeting.
    """
    defs = []
    if exterior_sheeting_thickness:
        defs.append(LayerDefinition("exterior", exterior_sheeting_thickness, role=LayerRole.EXTERIOR, material=sheeting_material))
    defs.append(LayerDefinition("core", None, role=LayerRole.CORE, material=core_material))
    if interior_sheeting_thickness:
        defs.append(LayerDefinition("interior", interior_sheeting_thickness, role=LayerRole.INTERIOR, material=sheeting_material))
    return LayerStructure(defs)


def _stud_wall(standard_beam_width=60.0, **kwargs):
    """The library's stud wall: :func:`stud_wall_type` with 60 wide framing by default."""
    return stud_wall_type(standard_beam_width=standard_beam_width, **kwargs)


#: Where the buildups shipped as JSON files live: one ``<name>.json`` per type.
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

#: The built-in types also shipped as JSON files (their factories' defaults), see :func:`write_buildup_files`.
BUNDLED_TYPES = ("awrhho05b", "awrhhi01a", "awmhhi01a")

#: Factories of the built-in buildups, by name.  Each takes keyword arguments to vary it.
#: They are the built-in buildups of :class:`~timber_design_populator.Library`.
BUILDUPS = {
    "stud_wall": _stud_wall,
    "awrhho05b": dataholz.awrhho05b,
    "awrhhi01a": dataholz.awrhhi01a,
    "awmhhi01a": dataholz.awmhhi01a,
}


def list_buildups(library=None):
    """The names of the buildups of *library*: the built-in ones and those of the user library by default.

    Returns
    -------
    list[str]
    """
    from timber_design_populator.library import default_library

    return (library or default_library()).names("buildup")


def get_buildup(name, library=None, **kwargs):
    """A buildup by name, from *library* (default: :func:`~timber_design_populator.default_library`).

    Parameters
    ----------
    name : str
        One of :func:`list_buildups`.
    library : :class:`~timber_design_populator.Library`, optional
    kwargs : dict, optional
        Passed to a built-in buildup's factory, e.g. ``stud_spacing=400``.

    Returns
    -------
    :class:`Buildup`
    """
    from timber_design_populator.library import default_library

    return (library or default_library()).get(name, "buildup", **kwargs)


def list_buildup_files():
    """The buildups shipped as JSON files, by name.

    Returns
    -------
    dict[str, str]
        Name -> file path.
    """
    if not os.path.isdir(DATA_DIR):
        return {}
    return {os.path.splitext(f)[0]: os.path.join(DATA_DIR, f) for f in sorted(os.listdir(DATA_DIR)) if f.endswith(".json")}


def stud_panel(
    panel=None,
    standard_beam_width=None,
    # Stud agent
    stud_spacing=None,
    stud_width=None,
    # Edge agent
    edge_stud_width=None,
    top_plate_beam_width=None,
    bottom_plate_beam_width=None,
    standard_beam_width_increment=None,
    # Panel-level
    joint_rule_overrides=None,
    default_detail_sets=None,
    max_distance=None,
):
    """Create a populator for a standard stud-framed wall panel: :func:`~timber_design_populator.stud_wall_type` for the panel's own layers.

    Uses the panel's exterior, core and interior role layers
    (see :class:`~archkit.elements.LayerStructure`): the exterior and
    interior layers, when present, each receive a
    :class:`~timber_design_populator.PlateAgent` and the core layer
    receives the framing agents.  A panel without a ``layer_structure`` has a
    single full-thickness core layer, so only framing is generated.

    Default feature agents are provided for openings, MEP penetrations,
    niches, and manually routed linear services (the ``Framed*`` detail sets
    and :class:`~timber_design_populator.LinearServiceDetailSet`).  A feature with
    its own ``detail_set`` (including the connection details panel joints put on
    their interfaces) is built by that instead.

    Parameters
    ----------
    panel : :class:`archkit.elements.Panel`
        The panel to populate.
    standard_beam_width : float, optional
        Default width for every framing beam category not given an explicit
        width below.
    stud_spacing : float, optional
        On-centre spacing between studs.  ``None`` → ``stud_width * 8``.
        ``0`` → no studs.
    stud_width : float, optional
        Explicit width for intermediate stud beams.
    edge_stud_width : float, optional
        Explicit width for vertical edge studs.
    top_plate_beam_width : float, optional
        Explicit width for top plate beams.
    bottom_plate_beam_width : float, optional
        Explicit width for bottom plate beams.
    standard_beam_width_increment : float, optional
        Rounding increment for edge-beam widths.
    joint_rule_overrides : list, optional
        Panel-level joint rules held by the populator.  They are tried on a
        cluster only after the owning agents' own rules have failed, so they
        act as a panel-wide fallback rather than overriding an agent.
    default_detail_sets : dict, optional
        Mapping from panel feature class to a detail set (or agent prototype), replacing the
        built-in default for that class.
    max_distance : float, optional
        Maximum gap distance applied to all joint finding and creation.
        ``None`` (the default) resolves to ``PanelPopulator``'s own default.
    """
    buildup = stud_wall_type(
        panel.layer_structure,
        standard_beam_width=standard_beam_width,
        stud_spacing=stud_spacing,
        stud_width=stud_width,
        edge_stud_width=edge_stud_width,
        top_plate_beam_width=top_plate_beam_width,
        bottom_plate_beam_width=bottom_plate_beam_width,
        standard_beam_width_increment=standard_beam_width_increment,
        joint_rule_overrides=joint_rule_overrides,
        default_detail_sets=default_detail_sets,
        max_distance=max_distance,
    )
    return buildup.populator(panel)


def write_buildup_files(directory=None):
    """Write the JSON file of every type in :data:`BUNDLED_TYPES`, from its factory's defaults.

    Run it after changing one of those factories, to update the shipped files.

    Parameters
    ----------
    directory : str, optional
        Default: :data:`DATA_DIR`.

    Returns
    -------
    list[str]
        The files written.
    """
    directory = directory or DATA_DIR
    if not os.path.isdir(directory):
        os.makedirs(directory)
    paths = []
    for name in BUNDLED_TYPES:
        path = os.path.join(directory, name + ".json")
        save_buildup(get_buildup(name), path)
        paths.append(path)
    return paths


def save_buildup(buildup, filepath):
    """Write *buildup* to a JSON file, e.g. to share a type made in Grasshopper."""
    json_dump(buildup, filepath, pretty=True)


def load_buildup(filepath):
    """Read a buildup from a JSON file written by :func:`save_buildup`.

    Parameters
    ----------
    filepath : str
        The file, or the name of a shipped type (see :func:`list_buildup_files`).

    Returns
    -------
    :class:`Buildup`
    """
    if not os.path.isfile(filepath) and filepath in list_buildup_files():
        filepath = list_buildup_files()[filepath]
    buildup = json_load(filepath)
    if not isinstance(buildup, Buildup):
        raise TypeError("{} holds a {}, not a Buildup.".format(filepath, type(buildup).__name__))
    return buildup
