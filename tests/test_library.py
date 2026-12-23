"""The library: named buildups, feature details, joint details and joint detail rules, through folders and the built-in entries."""

import json
import os
import warnings

import pytest
from compas.data import json_dump
from compas.data import json_dumps
from compas.data import json_loads
from compas.geometry import Point
from compas.geometry import Polyline
from compas.geometry import Vector
from compas_timber.connections import JointTopology

from archkit.connections import PanelLButtJoint
from archkit.elements import LayerDefinition
from archkit.elements import LayerStructure
from archkit.elements import Panel
from archkit.model import ArchModel
from archkit.panel_features import Opening

from timber_design_populator import Buildup
from timber_design_populator import CutThroughDetailSet
from timber_design_populator import FramedOpeningDetailSet
from timber_design_populator import JointDetailRule
from timber_design_populator import JointDetailRules
from timber_design_populator import LGenericPanelJointDetail
from timber_design_populator import Library
from timber_design_populator import LibraryEntry
from timber_design_populator import PanelPopulator
from timber_design_populator import PlateAgent
from timber_design_populator import StudAgent
from timber_design_populator import populate_model
from timber_design_populator import populators_for_model
from timber_design_populator import project_library_path
from timber_design_populator.detail_sets import LGenericPanelJointDetailSet
from timber_design_populator.library import BUILTIN
from timber_design_populator.library import KIND_FOLDERS
from timber_design_populator.library import PROJECT_FOLDER
from timber_design_populator.library import USER_LIBRARY_ENV
from timber_design_populator.library import user_library_path

LENGTH, HEIGHT = 4000.0, 2700.0


def _buildup(name="my_wall", **kwargs):
    layers = LayerStructure([LayerDefinition("exterior", 20.0), LayerDefinition("core"), LayerDefinition("interior", 15.0)])
    kwargs.setdefault("standard_beam_width", 60)
    return Buildup(name, layers, agents=[PlateAgent("exterior"), StudAgent("core", stud_spacing=625), PlateAgent("interior")], **kwargs)


def _wall(thickness=200.0):
    outline = Polyline([Point(0, 0, 0), Point(LENGTH, 0, 0), Point(LENGTH, HEIGHT, 0), Point(0, HEIGHT, 0), Point(0, 0, 0)])
    return Panel.from_outline_thickness(outline, thickness)


def _window(panel):
    outline = Polyline([Point(1200, 900, 0), Point(2400, 900, 0), Point(2400, 2100, 0), Point(1200, 2100, 0), Point(1200, 900, 0)])
    return Opening.from_outline_panel(outline, panel)


def _populate(pop, panel):
    model = ArchModel()
    model.add_element(panel)
    pop.populate_elements()
    pop.join_elements()
    pop.process_joinery()
    pop.merge_with_model(model)
    return model


def _corner(buildup_a="my_wall", buildup_b="my_wall", joint_type=PanelLButtJoint, detail=None):
    """Two walls meeting at a corner, naming their buildups, joined as CT: Model joins them."""
    polyline_a = Polyline([Point(0, 0, 0), Point(0, 0, 2700), Point(4000, 0, 2700), Point(4000, 0, 0), Point(0, 0, 0)])
    polyline_b = Polyline([Point(0, 0, 0), Point(0, 0, 2700), Point(0, 3000, 2700), Point(0, 3000, 0), Point(0, 0, 0)])
    panel_a = Panel.from_outline_thickness(polyline_a, 200.0, vector=Vector(0, 1, 0))
    panel_b = Panel.from_outline_thickness(polyline_b, 200.0, vector=Vector(1, 0, 0))
    panel_a.attributes["buildup"] = buildup_a
    panel_b.attributes["buildup"] = buildup_b
    model = ArchModel()
    for panel in (panel_a, panel_b):
        model.add_element(panel)
    joint_type.create(model, panel_a, panel_b, topology=JointTopology.TOPO_EDGE_EDGE, a_segment_index=0, b_segment_index=0, detail=detail)
    model.process_joinery()
    return model, panel_a, panel_b


@pytest.fixture
def folder(tmp_path):
    return str(tmp_path / "lib")


# =============================================================================
# lookup
# =============================================================================


def test_the_built_in_entries():
    library = Library(builtin=True)
    assert {"stud_wall", "awrhho05b", "awrhhi01a", "awmhhi01a"} <= set(library.names("buildup"))
    assert {"framed_opening", "cut_through"} <= set(library.names("feature_detail"))
    assert {"l_generic", "t_generic", "splice"} <= set(library.names("joint_detail"))
    assert library.names("joint_rules") == ["generic"]
    assert library.where("awrhho05b") == BUILTIN
    assert isinstance(library.get("framed_opening"), FramedOpeningDetailSet)
    assert library.get("awrhho05b").category == "wall"


def test_a_built_in_factory_takes_arguments_and_gives_fresh_items():
    library = Library()
    a = library.get("stud_wall", stud_spacing=400)
    b = library.get("stud_wall")
    assert a is not b
    assert [agent.stud_spacing for agent in a.agents if isinstance(agent, StudAgent)] == [400]


def test_a_missing_name_lists_the_names_there_are():
    with pytest.raises(KeyError) as e:
        Library().get("nope", "buildup")
    assert "awrhho05b" in e.value.args[0]


def test_a_name_of_two_kinds_needs_the_kind():
    library = Library()
    with pytest.raises(KeyError) as e:
        library.get("column_joist")
    assert "give the kind" in e.value.args[0]
    assert library.get("column_joist", "joint_detail").__class__.__name__ == "ColumnJoistDetail"


def test_save_writes_an_entry_file_and_finds_it(folder):
    library = Library([folder])
    path = library.save(_buildup(reference={"source": "test"}), description="A test wall")
    assert path == os.path.join(folder, "buildups", "my_wall.json")
    assert library.where("my_wall") == path
    assert library.describe("my_wall") == "A test wall"
    got = library.get("my_wall")
    assert isinstance(got, Buildup) and got.name == "my_wall"
    assert got is not library.get("my_wall")  # a copy each time
    entry = json_loads(open(path).read())
    assert isinstance(entry, LibraryEntry) and entry.reference == {"source": "test"}


def test_save_does_not_overwrite_unless_asked(folder):
    library = Library([folder])
    library.save(_buildup())
    with pytest.raises(ValueError):
        library.save(_buildup())
    library.save(_buildup(standard_beam_width=80), overwrite=True)
    assert library.get("my_wall").standard_beam_width == 80


def test_a_stored_entry_takes_no_arguments(folder):
    library = Library([folder])
    library.save(_buildup())
    with pytest.raises(TypeError):
        library.get("my_wall", stud_spacing=400)


def test_names_that_cannot_be_file_names_are_refused(folder):
    with pytest.raises(ValueError):
        Library([folder]).save(_buildup("a/b"))


def test_every_kind_saves_to_its_folder(folder):
    library = Library([folder], builtin=False)
    library.save(CutThroughDetailSet(), name="my_cut")
    library.save(LGenericPanelJointDetail(backing_studs=True), name="l_backing")
    library.save(JointDetailRules([JointDetailRule(detail="l_backing")]), name="project")
    for kind, name in (("feature_detail", "my_cut"), ("joint_detail", "l_backing"), ("joint_rules", "project")):
        assert os.path.isfile(os.path.join(folder, KIND_FOLDERS[kind], name + ".json"))
        assert library.names(kind) == [name]
    assert library.get("l_backing").backing_studs is True


def test_a_bare_item_file_is_an_entry_named_by_its_item(folder):
    os.makedirs(os.path.join(folder, "buildups"))
    json_dump(_buildup("from_gh"), os.path.join(folder, "buildups", "whatever.json"))
    os.makedirs(os.path.join(folder, "feature_details"))
    json_dump(CutThroughDetailSet(), os.path.join(folder, "feature_details", "cut.json"))
    library = Library([folder])
    assert library.get("from_gh").name == "from_gh"
    assert isinstance(library.get("cut"), CutThroughDetailSet)  # no name of its own: the file's


def test_a_file_in_the_wrong_folder_or_broken_is_reported_not_fatal(folder):
    os.makedirs(os.path.join(folder, "joint_details"))
    json_dump(_buildup(), os.path.join(folder, "joint_details", "wrong.json"))
    with open(os.path.join(folder, "joint_details", "broken.json"), "w") as f:
        f.write("{")
    library = Library([folder])
    assert len(library.errors) == 2
    assert "l_generic" in library.names("joint_detail")


def test_the_first_folder_wins_and_hiding_another_folder_is_warned(tmp_path):
    project, user = str(tmp_path / "project"), str(tmp_path / "user")
    Library([user]).save(_buildup(standard_beam_width=60))
    Library([project]).save(_buildup(standard_beam_width=80))
    with pytest.warns(UserWarning, match="hides"):
        library = Library([project, user])
    assert library.get("my_wall").standard_beam_width == 80
    assert library.where("my_wall").startswith(project)
    assert [(kind, name) for kind, name, _, _ in library.shadowed] == [("buildup", "my_wall")]


def test_a_folder_overrides_a_built_in_entry_quietly(folder):
    Library([folder]).save(_buildup("stud_wall"))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        library = Library([folder])
    assert library.where("stud_wall").startswith(folder)
    assert library.shadowed[0][3] == BUILTIN


def test_aliases_find_renamed_entries(folder):
    library = Library([folder])
    library.save(_buildup("exterior_wall_v2"), aliases=["exterior_wall"])
    assert library.get("exterior_wall").name == "exterior_wall_v2"
    assert library.names("buildup").count("exterior_wall") == 0


def test_write_builtin_starts_a_folder_that_reads_back(folder):
    files = Library().write_builtin(folder)
    assert len(files) == len(Library().entries())
    library = Library([folder], builtin=False)
    assert library.names() == Library(builtin=True).names()
    assert library.get("awrhho05b").category == "wall"


def test_project_and_user_folders(tmp_path, monkeypatch):
    gh = tmp_path / "job" / "model.gh"
    gh.parent.mkdir()
    gh.write_text("")
    assert project_library_path(str(gh)) == str(tmp_path / "job" / PROJECT_FOLDER)
    monkeypatch.setenv(USER_LIBRARY_ENV, str(tmp_path / "user"))
    assert user_library_path() == str(tmp_path / "user")
    assert Library.for_file(str(gh)).paths == [str(tmp_path / "job" / PROJECT_FOLDER), str(tmp_path / "user")]


def test_the_catalog_for_revit_has_every_buildup_with_its_layers(folder):
    from archkit.exchange import layer_structure_from_pb
    from archkit.exchange import read_buildup_catalog

    library = Library([folder])
    library.save(_buildup(category="wall"), description="A test wall")
    catalog = library.write_catalog()
    path = os.path.join(folder, "buildup_catalog.pb")
    assert read_buildup_catalog(path) == catalog
    by_name = {b.name: b for b in catalog.buildups}
    assert set(by_name) == set(library.names("buildup"))
    mine = by_name["my_wall"]
    assert (mine.category, mine.description, mine.HasField("thickness")) == ("wall", "A test wall", False)
    assert [d.name for d in layer_structure_from_pb(mine.layers).layer_defs] == ["exterior", "core", "interior"]
    assert by_name["awrhho05b"].thickness == 247.0 and by_name["awrhho05b"].reference["source"] == "dataholz.eu"
    library.write_catalog()
    assert open(path, "rb").read() == catalog.SerializeToString(deterministic=True)  # the same bytes every time


# =============================================================================
# names in buildups, populators and features
# =============================================================================


def test_a_populator_takes_a_buildup_name(folder):
    library = Library([folder])
    library.save(_buildup())
    pop = PanelPopulator(_wall(), "my_wall", library=library)
    assert pop.buildup.name == "my_wall"
    assert pop.panel_type is pop.buildup  # deprecated name


def test_buildups_refer_to_detail_sets_by_name(folder):
    library = Library([folder])
    library.save(FramedOpeningDetailSet(), name="my_opening")
    buildup = _buildup(default_detail_sets={Opening: "my_opening"})
    library.save(buildup)
    reloaded = Library([folder]).get("my_wall")
    assert reloaded.default_detail_sets == {Opening: "my_opening"}  # the name is kept, not the set
    panel = _wall()
    panel.add_feature(_window(panel))
    pop = PanelPopulator(panel, reloaded, library=library)
    assert isinstance(pop.default_detail_sets[Opening], FramedOpeningDetailSet)
    _populate(pop, panel)
    assert pop.debug_info.feature_errors == []
    assert any(agent.__class__.__name__ == "VoidFramingDetailAgent" for agent in pop.agents)


def test_a_detail_set_name_that_does_not_resolve_is_reported(folder):
    panel = _wall()
    panel.add_feature(_window(panel))
    pop = PanelPopulator(panel, _buildup(default_detail_sets={Opening: "nope"}), library=Library([folder]))
    _populate(pop, panel)
    messages = [e.message for e in pop.debug_info.feature_errors]
    assert len(messages) == 1 and "nope" in messages[0] and "Opening features get no detail" in messages[0]


def test_a_feature_names_its_detail_set():
    panel = _wall()
    window = _window(panel)
    window.detail_set = "cut_through"
    panel.add_feature(window)
    pop = PanelPopulator(panel, _buildup(), library=Library())
    _populate(pop, panel)
    assert pop.debug_info.feature_errors == []
    assert window.detail_set == "cut_through"  # the feature keeps the name
    assert not any(agent.__class__.__name__ == "VoidFramingDetailAgent" for agent in pop.agents)


def test_a_feature_detail_name_that_does_not_resolve_is_reported():
    panel = _wall()
    window = _window(panel)
    window.detail_set = "nope"
    panel.add_feature(window)
    pop = PanelPopulator(panel, _buildup(), library=Library())
    _populate(pop, panel)
    assert any("nope" in e.message for e in pop.debug_info.feature_errors)


def test_the_category_round_trips_and_is_kept_by_derive():
    buildup = _buildup(category="slab")
    assert json_loads(json_dumps(buildup)).category == "slab"
    assert buildup.derive(name="x").category == "slab"
    assert _buildup().category == "generic"


def test_apply_names_the_buildup_on_the_panel():
    panel = _wall()
    _buildup().apply(panel)
    assert panel.attributes["buildup"] == "my_wall"


# =============================================================================
# joints
# =============================================================================


def _library_with_wall(folder):
    library = Library([folder])
    library.save(_buildup())
    library.save(_buildup("other_wall", category="wall"))
    return library


def _interface_sets(populated):
    return [type(i.detail_set).__name__ if i.detail_set is not None else None for panel in populated.panels for i in panel.interfaces]


def test_populators_for_model_follow_the_panels_buildup_names(folder):
    library = _library_with_wall(folder)
    model, panel_a, panel_b = _corner()
    panel_b.attributes["buildup"] = None
    panel_b.attributes["panel_type"] = "other_wall"  # the older attribute still works
    populators, messages = populators_for_model(model, library=library)
    assert messages == []
    assert sorted(pop.buildup.name for pop in populators) == ["my_wall", "other_wall"]


def test_populators_for_model_reports_panels_without_a_buildup(folder):
    library = _library_with_wall(folder)
    model, panel_a, panel_b = _corner(buildup_b=None)
    populators, messages = populators_for_model(model, library=library)
    assert len(populators) == 1 and "names no buildup" in messages[0]
    populators, messages = populators_for_model(model, library=library, default="my_wall")
    assert len(populators) == 2 and messages == []
    model, _, _ = _corner(buildup_b="nope")
    populators, messages = populators_for_model(model, library=library)
    assert len(populators) == 1 and "nope" in messages[0]


def test_a_joint_names_its_detail_and_keeps_the_name(folder):
    library = _library_with_wall(folder)
    model, _, _ = _corner(detail="l_generic")
    populators, _ = populators_for_model(model, library=library)
    populated, debug = populate_model(model, populators, library=library)
    assert _interface_sets(populated) == ["LGenericPanelJointDetailSet"] * 2
    assert [j.detail for j in populated.joints] == ["l_generic"]
    assert json_loads(json_dumps(model)).joints  # a model with a named detail serializes


def test_a_joint_detail_name_that_does_not_resolve_is_reported(folder):
    library = _library_with_wall(folder)
    model, _, _ = _corner(detail="nope")
    populators, _ = populators_for_model(model, library=library)
    populated, debug = populate_model(model, populators, library=library)
    assert _interface_sets(populated) == [None, None]
    assert any("nope" in e.message for e in debug.feature_errors)


def test_joint_rules_give_a_joint_without_a_detail_one(folder):
    library = _library_with_wall(folder)
    model, _, _ = _corner()
    populators, _ = populators_for_model(model, library=library)
    populated, _ = populate_model(model, populators, library=library)
    assert _interface_sets(populated) == [None, None]  # no rules: no detail
    populated, _ = populate_model(model, populators, library=library, joint_rules="generic")
    assert _interface_sets(populated) == ["LGenericPanelJointDetailSet"] * 2
    assert [j.detail for j in populated.joints] == [None]  # the model is not changed


def test_a_joints_own_detail_wins_over_the_rules(folder):
    library = _library_with_wall(folder)
    library.save(LGenericPanelJointDetail(backing_studs=True), name="l_backing")
    model, _, _ = _corner(detail="l_backing")
    rules = JointDetailRules([JointDetailRule(detail="l_generic")])
    populators, _ = populators_for_model(model, library=library)
    populated, _ = populate_model(model, populators, library=library, joint_rules=rules)
    sets = [i.detail_set for panel in populated.panels for i in panel.interfaces]
    assert all(isinstance(s, LGenericPanelJointDetailSet) for s in sets)
    assert any(s.backing_positions for s in sets)  # the backing studs of the joint's own detail


def test_an_unknown_rules_name_is_reported(folder):
    library = _library_with_wall(folder)
    model, _, _ = _corner()
    populators, _ = populators_for_model(model, library=library)
    _, debug = populate_model(model, populators, library=library, joint_rules="nope")
    assert any("nope" in e.message for e in debug.feature_errors)


class _Joint(object):
    def __init__(self, topology):
        self.topology = topology


class _LJoint(PanelLButtJoint):
    def __init__(self):  # no panels needed to match a rule
        self.topology = JointTopology.TOPO_EDGE_EDGE


def test_the_most_specific_rule_wins():
    wall, other, floor = _buildup("wall_a", category="wall"), _buildup("wall_b", category="wall"), _buildup("slab", category="slab")
    rules = JointDetailRules(
        [
            JointDetailRule(detail="any"),
            JointDetailRule("wall", "wall", detail="wall_wall"),
            JointDetailRule("wall_a", "wall", detail="a_wall"),
            JointDetailRule("wall", "slab", detail="wall_floor", topology="EDGE_FACE"),
            JointDetailRule(detail="l_any", joint_type="PanelLButtJoint"),
        ]
    )
    l_joint = _Joint(JointTopology.TOPO_EDGE_EDGE)
    assert rules.detail_for(l_joint, wall, other) == "a_wall"
    assert rules.detail_for(l_joint, other, wall) == "a_wall"  # either way round
    assert rules.detail_for(l_joint, other, other) == "wall_wall"
    assert rules.detail_for(l_joint, wall, floor) == "any"  # wall_floor is for T joints
    assert rules.detail_for(_Joint(JointTopology.TOPO_EDGE_FACE), floor, other) == "wall_floor"
    assert rules.detail_for(_LJoint(), floor, floor) == "l_any"
    assert JointDetailRules().detail_for(l_joint, wall, other) is None


def test_the_generic_rules():
    rules = Library().get("generic")
    assert rules.detail_for(_LJoint(), None, None) == "l_generic"
    assert rules.detail_for(_Joint(JointTopology.TOPO_EDGE_EDGE), None, None) is None
    assert json_loads(json_dumps(rules)).rules[0].detail == "l_generic"


# =============================================================================
# the former names
# =============================================================================


def test_files_saved_as_panel_types_load_as_buildups(tmp_path):
    data = json.loads(json_dumps(_buildup()))
    data["dtype"] = "timber_design_populator.panel_types/PanelType"
    path = tmp_path / "old.json"
    path.write_text(json.dumps(data))
    from compas.data import json_load

    assert isinstance(json_load(str(path)), Buildup)


def test_the_former_names_still_work_and_warn():
    import timber_design_populator as tdp

    assert tdp.PanelType is Buildup
    with pytest.warns(DeprecationWarning):
        assert tdp.get_panel_type("stud_wall").name == "stud_wall"
    with pytest.warns(DeprecationWarning):
        assert "stud_wall" in tdp.list_panel_types()
