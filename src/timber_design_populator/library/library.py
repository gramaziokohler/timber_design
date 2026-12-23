"""A layered library of named buildups, feature details, joint details and joint detail rules."""

from __future__ import annotations

import os
import warnings

from compas.data import Data
from compas.data import json_dump
from compas.data import json_load

BUILDUP = "buildup"
FEATURE_DETAIL = "feature_detail"
JOINT_DETAIL = "joint_detail"
JOINT_RULES = "joint_rules"

#: The kinds of library entries, in lookup order when no kind is given.
KINDS = (BUILDUP, FEATURE_DETAIL, JOINT_DETAIL, JOINT_RULES)

#: The folder of each kind in a library directory.
KIND_FOLDERS = {
    BUILDUP: "buildups",
    FEATURE_DETAIL: "feature_details",
    JOINT_DETAIL: "joint_details",
    JOINT_RULES: "joint_rules",
}

#: The name of the project library folder next to a .gh or .rvt file, see :meth:`Library.for_file`.
PROJECT_FOLDER = "timber_design_library"

#: The file name of the buildup catalog a host such as Revit reads, in a library folder, see :meth:`Library.write_catalog`.
CATALOG_FILE = "buildup_catalog.pb"

#: Overrides the user library folder when set.
USER_LIBRARY_ENV = "TIMBER_DESIGN_LIBRARY"

BUILTIN = "built-in"


def user_library_path():
    """The user library folder: ``%APPDATA%/timber_design/library`` (``~/.timber_design/library`` elsewhere), or :data:`USER_LIBRARY_ENV`.

    Returns
    -------
    str
    """
    override = os.environ.get(USER_LIBRARY_ENV)
    if override:
        return override
    appdata = os.environ.get("APPDATA")
    if appdata:
        return os.path.join(appdata, "timber_design", "library")
    return os.path.join(os.path.expanduser("~"), ".timber_design", "library")


def project_library_path(filepath):
    """The project library folder of a .gh or .rvt file (or of a folder): :data:`PROJECT_FOLDER` next to it.

    Returns
    -------
    str
    """
    directory = filepath if os.path.isdir(filepath) else os.path.dirname(os.path.abspath(filepath))
    return os.path.join(directory, PROJECT_FOLDER)


def kind_of(item):
    """The library kind of *item*: :data:`BUILDUP`, :data:`FEATURE_DETAIL`, :data:`JOINT_DETAIL` or :data:`JOINT_RULES`.

    Raises
    ------
    TypeError
        If *item* is none of these.
    """
    from timber_design_populator.buildups import Buildup
    from timber_design_populator.detail_sets.detail_agent_set import DetailAgentSet
    from timber_design_populator.panel_joint_details.panel_joint_detail import PanelJointDetail

    from .joint_detail_rules import JointDetailRules

    for cls, kind in ((Buildup, BUILDUP), (DetailAgentSet, FEATURE_DETAIL), (PanelJointDetail, JOINT_DETAIL), (JointDetailRules, JOINT_RULES)):
        if isinstance(item, cls):
            return kind
    raise TypeError("{!r} is not a buildup, detail set, panel joint detail or joint detail rules: it cannot go in a library.".format(item))


class LibraryEntry(Data):
    """A named item of a :class:`Library`, with what is known about it.

    Parameters
    ----------
    name : str
        The name models refer to it by.  Treat it as an id: renaming breaks references, so give
        the old name in *aliases* instead.
    item : :class:`compas.data.Data`
        The buildup, detail set, panel joint detail or joint detail rules.
    kind : str, optional
        One of :data:`KINDS`.  Default: from the item's type.
    description : str, optional
    reference : dict, optional
        Where it comes from, e.g. ``{"source": "dataholz.eu", "id": "awrhho05b"}``.
    attributes : dict, optional
    aliases : list[str], optional
        Former names that still find this entry.
    """

    @property
    def __data__(self):
        return {
            "name": self.name,
            "item": self.item,
            "kind": self.kind,
            "description": self.description,
            "reference": self.reference,
            "attributes": self.attributes,
            "aliases": self.aliases,
        }

    def __init__(self, name, item, kind=None, description=None, reference=None, attributes=None, aliases=None):
        super().__init__(name=name)
        self.item = item
        self.kind = kind or kind_of(item)
        if self.kind not in KINDS:
            raise ValueError("Unknown library kind {!r}; the kinds are {}.".format(self.kind, ", ".join(KINDS)))
        self.description = description or ""
        self.reference = dict(reference) if reference else {}
        self.attributes = dict(attributes) if attributes else {}
        self.aliases = list(aliases) if aliases else []

    def __repr__(self):
        return "LibraryEntry({!r}, {})".format(self.name, self.kind)


class _Record(object):
    """An entry as a layer holds it: a factory (built-in) or a stored item, and where it came from."""

    def __init__(self, name, kind, source, factory=None, entry=None, aliases=None, description=""):
        self.name = name
        self.kind = kind
        self.source = source
        self.factory = factory
        self.entry = entry
        self.aliases = list(aliases or (entry.aliases if entry else []))
        self.description = entry.description if entry else description

    def make(self, kwargs):
        if self.factory is not None:
            return self.factory(**kwargs)
        if kwargs:
            raise TypeError(
                "{} {!r} from {} is stored, not made by a factory: it takes no arguments (got {}).".format(self.kind, self.name, self.source, ", ".join(sorted(kwargs)))
            )
        return self.entry.item.copy()


class Library(object):
    """Named buildups, feature details, joint details and joint detail rules, looked up through layers.

    The layers are folders, searched in order, then the built-in entries: typically the project
    folder next to the .gh or .rvt file (see :meth:`for_file`), then the user folder (see
    :func:`user_library_path`).  The first layer that has a name wins; an entry that hides one
    of a later layer is reported in :attr:`shadowed` (and warned about).

    A folder holds one JSON file per entry in a subfolder per kind (:data:`KIND_FOLDERS`), e.g.
    ``buildups/awrhho05b.json``: a :class:`LibraryEntry`, or a bare item (named by its ``name``,
    or else by the file name).

    Models refer to entries by name, e.g. ``panel.attributes["buildup"]``, a feature's
    ``detail_set`` or a joint's ``detail``; the populate stage resolves the names here.

    Parameters
    ----------
    paths : list[str], optional
        The folders, first searched first.  Missing folders are skipped (and created on save).
    builtin : bool, optional
        Include the built-in entries after the folders.  Default ``True``.
    """

    def __init__(self, paths=None, builtin=True):
        self.paths = [os.path.abspath(p) for p in paths or [] if p]
        self.builtin = builtin
        self.shadowed = []
        self.errors = []
        self._layers = []
        self.reload()

    def __repr__(self):
        return "Library({}{})".format(self.paths, ", builtin" if self.builtin else "")

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------

    @classmethod
    def default(cls):
        """The user folder and the built-in entries."""
        return cls([user_library_path()])

    @classmethod
    def for_file(cls, filepath):
        """The project folder of *filepath* (a .gh or .rvt file, or a folder), the user folder and the built-in entries."""
        return cls([project_library_path(filepath), user_library_path()])

    def reload(self):
        """Read the folders again, e.g. after files were added by hand."""
        self._layers = [self._read_folder(path) for path in self.paths]
        if self.builtin:
            from .builtin import builtin_records

            self._layers.append(_index(builtin_records()))
        self._find_shadowed()

    def _read_folder(self, path):
        records = []
        for kind in KINDS:
            folder = os.path.join(path, KIND_FOLDERS[kind])
            if not os.path.isdir(folder):
                continue
            for filename in sorted(os.listdir(folder)):
                if not filename.endswith(".json"):
                    continue
                filepath = os.path.join(folder, filename)
                try:
                    entry = _load_entry(filepath, kind)
                except Exception as e:  # a broken file must not hide the rest of the library
                    self.errors.append("{}: {}".format(filepath, e))
                    continue
                records.append(_Record(entry.name, kind, filepath, entry=entry))
        return _index(records)

    def _find_shadowed(self):
        self.shadowed = []
        seen = {}
        for layer in self._layers:
            for key, record in layer["names"].items():
                if key in seen:
                    self.shadowed.append((record.kind, record.name, seen[key].source, record.source))
                else:
                    seen[key] = record
        for kind, name, winner, hidden in self.shadowed:
            if hidden != BUILTIN:  # overriding a built-in entry in a folder is what folders are for
                warnings.warn("Library {} {!r} from {} hides the one from {}.".format(kind, name, winner, hidden))

    # ------------------------------------------------------------------
    # lookup
    # ------------------------------------------------------------------

    def names(self, kind=None):
        """The names of the entries of *kind* (or of every kind), sorted.

        Returns
        -------
        list[str]
        """
        kinds = [kind] if kind else KINDS
        names = set()
        for layer in self._layers:
            names.update(name for (k, name) in layer["names"] if k in kinds)
        return sorted(names)

    def _record(self, name, kind=None):
        if not isinstance(name, str):
            raise TypeError("A library name is a string, not {!r}.".format(name))
        kinds = [kind] if kind else list(KINDS)
        for k in kinds:
            if k not in KINDS:
                raise ValueError("Unknown library kind {!r}; the kinds are {}.".format(k, ", ".join(KINDS)))
        found = []
        for k in kinds:
            for layer in self._layers:
                record = layer["names"].get((k, name)) or layer["aliases"].get((k, name))
                if record is not None:
                    found.append(record)
                    break
        if not found:
            what = kind or "entry"
            raise KeyError("No library {} {!r}; there are: {}.".format(what, name, ", ".join(self.names(kind)) or "none"))
        if len(found) > 1:
            raise KeyError("{!r} names a {}; give the kind.".format(name, " and a ".join(r.kind for r in found)))
        return found[0]

    def __contains__(self, name):
        try:
            self._record(name)
        except KeyError:
            return False
        return True

    def get(self, name, kind=None, **kwargs):
        """A fresh copy of the entry named *name* (or one of its aliases).

        Parameters
        ----------
        name : str
        kind : str, optional
            One of :data:`KINDS`.  Needed only when entries of several kinds share the name.
        kwargs : dict, optional
            For a built-in factory entry, e.g. ``stud_spacing=400``.  A stored entry takes none.

        Returns
        -------
        :class:`compas.data.Data`

        Raises
        ------
        KeyError
            If there is no such entry; the message lists the names there are.
        """
        return self._record(name, kind).make(kwargs)

    def resolve(self, value, kind):
        """*value* itself, or the entry it names if it is a string."""
        if isinstance(value, str):
            return self.get(value, kind)
        return value

    def where(self, name, kind=None):
        """Where the entry named *name* comes from: its file, or :data:`BUILTIN`."""
        return self._record(name, kind).source

    def describe(self, name, kind=None):
        """The entry's description."""
        return self._record(name, kind).description

    def entries(self, kind=None):
        """``(kind, name, source)`` of every visible entry, sorted.

        Returns
        -------
        list[tuple[str, str, str]]
        """
        result = []
        for k in [kind] if kind else KINDS:
            for name in self.names(k):
                result.append((k, name, self.where(name, k)))
        return result

    # ------------------------------------------------------------------
    # saving
    # ------------------------------------------------------------------

    def save(self, item, name=None, path=None, description=None, reference=None, attributes=None, aliases=None, overwrite=False):
        """Write *item* to a library folder as a :class:`LibraryEntry`, and reload.

        Parameters
        ----------
        item : :class:`compas.data.Data`
            A buildup, detail set, panel joint detail or joint detail rules.
        name : str, optional
            Default: the item's ``name``.
        path : str, optional
            The folder.  Default: the first of :attr:`paths`.
        description, reference, attributes, aliases : optional
            See :class:`LibraryEntry`.  A buildup's reference defaults to its own.
        overwrite : bool, optional
            Replace an entry of that name in that folder.  Default ``False``.

        Returns
        -------
        str
            The file written.
        """
        path = path or (self.paths[0] if self.paths else None)
        if not path:
            raise ValueError("This library has no folder to save to.")
        kind = kind_of(item)
        name = name or getattr(item, "name", None)
        if not name or name == type(item).__name__:
            raise ValueError("Give the entry a name.")
        _check_name(name)
        if reference is None:
            reference = getattr(item, "reference", None)
        entry = LibraryEntry(name, item, kind=kind, description=description, reference=reference, attributes=attributes, aliases=aliases)
        folder = os.path.join(path, KIND_FOLDERS[kind])
        filepath = os.path.join(folder, name + ".json")
        if os.path.exists(filepath) and not overwrite:
            raise ValueError("{} exists; save with overwrite to replace it.".format(filepath))
        if not os.path.isdir(folder):
            os.makedirs(folder)
        json_dump(entry, filepath, pretty=True)
        if os.path.abspath(path) not in self.paths:
            self.paths.insert(0, os.path.abspath(path))
        self.reload()
        return filepath

    def write_catalog(self, filepath=None, names=None):
        """Write the buildups as a catalog for a host such as Revit: names, categories and layers, without agents.

        The Revit add-in makes a wall, floor or roof type of each buildup in the catalog of the project library.

        Parameters
        ----------
        filepath : str, optional
            Default: :data:`CATALOG_FILE` in the first of :attr:`paths`.
        names : list[str], optional
            Default: every buildup.  A buildup of a built-in factory is written with its defaults.

        Returns
        -------
        :class:`archkit.exchange.exchange_pb2.BuildupCatalog`
        """
        if filepath is None:
            if not self.paths:
                raise ValueError("This library has no folder to write the catalog to; give a file path.")
            filepath = os.path.join(self.paths[0], CATALOG_FILE)
        return _write_catalog(self, filepath, names if names is not None else self.names(BUILDUP))

    def write_builtin(self, path):
        """Write every built-in entry, with its factory's defaults, to the folder *path* (e.g. to start a project library from them).

        Returns
        -------
        list[str]
            The files written.
        """
        from .builtin import builtin_records

        written = []
        for record in builtin_records():
            folder = os.path.join(path, KIND_FOLDERS[record.kind])
            if not os.path.isdir(folder):
                os.makedirs(folder)
            filepath = os.path.join(folder, record.name + ".json")
            item = record.make({})
            entry = LibraryEntry(record.name, item, kind=record.kind, description=record.description, reference=getattr(item, "reference", None), aliases=record.aliases)
            json_dump(entry, filepath, pretty=True)
            written.append(filepath)
        return written


def _write_catalog(library, filepath, names):
    from archkit.exchange import PRECISION
    from archkit.exchange import buildup_to_pb
    from archkit.exchange import exchange_pb2
    from archkit.exchange import write_exchange

    catalog = exchange_pb2.BuildupCatalog()
    catalog.header.schema_version = 1
    catalog.header.unit = "mm"
    catalog.header.precision = PRECISION
    catalog.header.source = "timber_design"
    catalog.header.library = os.path.dirname(os.path.abspath(filepath))
    for name in sorted(names):
        buildup = library.get(name, BUILDUP)
        buildup_to_pb(name, buildup.layer_structure, catalog.buildups.add(), category=buildup.category, reference=buildup.reference, description=library.describe(name, BUILDUP))
    folder = os.path.dirname(os.path.abspath(filepath))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    write_exchange(catalog, filepath)
    return catalog


def _check_name(name):
    if not name or any(c in name for c in '\\/:*?"<>|') or name.strip() != name:
        raise ValueError("{!r} cannot name a library entry: it is also its file name.".format(name))


def _load_entry(filepath, kind):
    data = json_load(filepath)
    if isinstance(data, LibraryEntry):
        entry = data
    else:
        name = getattr(data, "name", None)
        if not name or name == type(data).__name__:
            name = os.path.splitext(os.path.basename(filepath))[0]
        entry = LibraryEntry(name, data, kind=kind_of(data), reference=getattr(data, "reference", None))
    if entry.kind != kind:
        raise ValueError("holds a {}, not a {} (it is in the {} folder).".format(entry.kind, kind, KIND_FOLDERS[kind]))
    return entry


def _index(records):
    names = {}
    aliases = {}
    for record in records:
        names[(record.kind, record.name)] = record
        for alias in record.aliases:
            aliases.setdefault((record.kind, alias), record)
    return {"names": names, "aliases": aliases}


_DEFAULT = []


def default_library():
    """The shared :meth:`Library.default`, read once.  Call ``default_library().reload()`` to see files added since."""
    if not _DEFAULT:
        _DEFAULT.append(Library.default())
    return _DEFAULT[0]
