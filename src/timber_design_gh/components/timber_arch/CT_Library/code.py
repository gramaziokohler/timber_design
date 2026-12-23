# r: timber_design>=0.3.1
"""The library of buildups, feature details, joint details and joint detail rules: the project folder next to this file, the user folder and the built-in entries."""

import Grasshopper

from timber_design_gh import document_path
from timber_design_gh import remark
from timber_design_gh import warning
from timber_design_populator import Library
from timber_design_populator import project_library_path
from timber_design_populator import user_library_path


class LibraryComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, folder: str, reload: bool, write_catalog: bool):
        paths = []
        if folder:
            paths.append(folder.strip())
        path = document_path(ghenv)
        if path:
            paths.append(project_library_path(path))
        else:
            remark(ghenv.Component, "Save the file to use a project library folder next to it.")
        paths.append(user_library_path())
        library = Library(paths)  # read again on every solve, so reload just re-runs it
        for message in library.errors:
            warning(ghenv.Component, message)
        for kind, name, winner, hidden in library.shadowed:
            remark(ghenv.Component, "{} {!r} from {} hides the one from {}.".format(kind, name, winner, hidden))
        if write_catalog:
            if path or folder:
                remark(ghenv.Component, "Wrote the buildup catalog for Revit to {}.".format(_write(library)))
            else:
                warning(ghenv.Component, "Save the file first: the catalog goes to its project library.")
        entries = ["{} {} ({})".format(kind, name, source) for kind, name, source in library.entries()]
        return library, entries, library.paths


def _write(library):
    import os

    from timber_design_populator.library import CATALOG_FILE

    filepath = os.path.join(library.paths[0], CATALOG_FILE)
    library.write_catalog(filepath)
    return filepath
