# r: timber_design>=0.3.1
"""A buildup, feature detail, joint detail or joint detail rules from the library, by name."""

import Grasshopper

from timber_design_gh import component_library
from timber_design_gh import describe_library_item
from timber_design_gh import error
from timber_design_gh import remark


class LibraryItemComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, library, name: str, kind: str):
        library = component_library(ghenv, library)
        kind = kind.strip() if kind else None
        try:
            names = library.names(kind)
        except ValueError as e:
            error(ghenv.Component, str(e))
            return None, None, None
        if not name:
            remark(ghenv.Component, "Give a name: {}.".format(", ".join(names)))
            return None, None, names
        try:
            item = library.get(name.strip(), kind)
        except (KeyError, ValueError) as e:
            error(ghenv.Component, e.args[0] if e.args else str(e))
            return None, None, names
        ghenv.Component.Message = "{} ({})".format(name.strip(), library.where(name.strip(), kind).split("\\")[-1])
        info = describe_library_item(item)
        description = library.describe(name.strip(), kind)
        return item, (description + "\n" + info) if description else info, names
