"""The names buildups had as panel types, kept for a release so older scripts and files keep working."""

from __future__ import annotations

import functools
import warnings

from .buildup import Buildup
from .builtin import BUILDUPS
from .builtin import get_buildup
from .builtin import list_buildup_files
from .builtin import list_buildups
from .builtin import load_buildup
from .builtin import save_buildup
from .builtin import write_buildup_files

#: Deprecated: :class:`Buildup`.  Also the class of files saved as ``timber_design_populator.panel_types/PanelType``.
PanelType = Buildup

#: Deprecated: :data:`BUILDUPS`.
PANEL_TYPES = BUILDUPS


def _deprecated(func, old):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        warnings.warn("{} is deprecated; use {}.".format(old, func.__name__), DeprecationWarning, stacklevel=2)
        return func(*args, **kwargs)

    wrapper.__name__ = old
    wrapper.__doc__ = "Deprecated: :func:`{}`.".format(func.__name__)
    return wrapper


get_panel_type = _deprecated(get_buildup, "get_panel_type")
list_panel_types = _deprecated(list_buildups, "list_panel_types")
list_panel_type_files = _deprecated(list_buildup_files, "list_panel_type_files")
write_panel_type_files = _deprecated(write_buildup_files, "write_panel_type_files")
load_panel_type = _deprecated(load_buildup, "load_panel_type")
save_panel_type = _deprecated(save_buildup, "save_panel_type")

__all__ = [
    "PanelType",
    "PANEL_TYPES",
    "get_panel_type",
    "list_panel_types",
    "list_panel_type_files",
    "write_panel_type_files",
    "load_panel_type",
    "save_panel_type",
]
