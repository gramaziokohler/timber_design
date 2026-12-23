# The Library

The library holds named **buildups**, **feature details**, **joint details** and **joint detail
rules**. Models refer to them by name, and the populate stage looks the names up:

- a panel's `attributes["buildup"]` names its buildup (set by `Buildup.apply()`, or by an import
  from Revit);
- a buildup's `default_detail_sets` may name feature details, e.g. `{Opening: "framed_opening"}`;
- a feature's `detail_set` and a panel joint's `detail` may be names.

The names stay in the model, so it keeps referring to the library entries: change an entry and
every model that names it is built the new way the next time it is populated.

## Where entries come from

A `Library` searches folders in order, then the built-in entries:

1. the **project library**: the folder `timber_design_library` next to the .gh or .rvt file
   (`Library.for_file(path)`);
2. the **user library**: `%APPDATA%/timber_design/library` (`~/.timber_design/library` elsewhere,
   or the `TIMBER_DESIGN_LIBRARY` environment variable);
3. the **built-in** entries: the shipped buildups (`stud_wall` and the dataholz.eu walls), the
   detail sets, the panel joint details and the `generic` joint detail rules.

The first layer that has a name wins. A project entry hiding a built-in one is how a project
changes a default; one folder hiding another is warned about (`library.shadowed`), and
`library.where(name)` tells which file an entry comes from.

A folder holds one JSON file per entry, in a subfolder per kind:

```
timber_design_library/
    buildups/my_wall.json
    feature_details/framed_opening.json
    joint_details/l_backing.json
    joint_rules/project.json
```

```python
from timber_design_populator import Library, LGenericPanelJointDetail

library = Library.for_file("C:/jobs/house/house.gh")
library.save(LGenericPanelJointDetail(backing_studs=True), name="l_backing", description="L corner with backing studs")
wall = library.get("awrhho05b")  # a fresh copy
stud_wall = library.get("stud_wall", stud_spacing=400)  # built-in entries are factories that take arguments
```

Names are ids: renaming an entry breaks the models and Revit types that name it. Save it under
the new name with the old one in `aliases` instead.

## Populating a model that names its buildups

```python
from timber_design_populator import populate_model, populators_for_model

populators, messages = populators_for_model(model, library=library)
populated, debug_info = populate_model(model, populators, library=library, joint_rules="generic")
```

`populators_for_model` makes a populator per panel for the buildup it names. A name that does
not resolve is reported, not raised.

## Joint detail rules

A panel joint without a detail gets one from the joint detail rules passed to `populate_model`
(or `add_panel_joint_details`). A rule matches each panel by its buildup's name or category, and
optionally the joint's topology or class:

```python
from timber_design_populator import JointDetailRule, JointDetailRules

rules = JointDetailRules(
    [
        JointDetailRule(detail="l_generic", joint_type="PanelLButtJoint"),
        JointDetailRule("wall", "wall", detail="l_backing", topology="EDGE_EDGE"),
        JointDetailRule("awrhho05b", "awrhho05b", detail="l_staggered", topology="EDGE_EDGE"),
    ],
    name="project",
)
```

The most specific rule wins: a buildup name over a category, a category over any panel. A joint
that has its own detail keeps it. The rules only choose what is built: the joint itself, and the
model, are left unchanged.

## In Grasshopper

- **CT: Library**: the library of the .gh file.
- **CT: Library Item**: an entry by name, and the names there are.
- **CT: Save To Library**: write a buildup, detail or rules to the project library.
- **CT: Populate From Library**: populate a model whose panels name their buildups.
- **CT: Create Populator** also takes a buildup name.
