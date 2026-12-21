"""Detail sets of the column-to-slab joints: one slab's side of a :class:`~timber_design_populator.ColumnSlabDetail`."""

from __future__ import annotations

import math
from typing import Optional

from archkit.elements import LayerRole
from archkit.panel_features import BeamConnectionInterface
from compas.geometry import Point
from compas.geometry import Polyline
from compas_timber.errors import FeatureApplicationError

from timber_design_populator.populator_agents.bearing_frame_detail_agent import BearingFrameDetailAgent
from timber_design_populator.populator_agents.bearing_joist_detail_agent import BearingJoistDetailAgent
from timber_design_populator.populator_agents.layer_cut_detail_agent import LayerCutDetailAgent
from timber_design_populator.populator_agents.void_framing_detail_agent import VoidFramingDetailAgent
from timber_design_populator.populator_agents.void_geometry import frame_on_layer_faces
from timber_design_populator.populator_agents.void_geometry import project_to_layer_midplane

from .detail_agent_set import DetailAgentSet


def footprint_rectangle(outline, offset_x, offset_y=None):
    """The axis-aligned rectangle around *outline* in populator space, grown by *offset_x* and *offset_y* on each side."""
    offset_y = offset_x if offset_y is None else offset_y
    xs = [p[0] for p in outline.points]
    ys = [p[1] for p in outline.points]
    z = outline.points[0][2]
    x0, x1, y0, y1 = min(xs) - offset_x, max(xs) + offset_x, min(ys) - offset_y, max(ys) + offset_y
    return Polyline([Point(x0, y0, z), Point(x1, y0, z), Point(x1, y1, z), Point(x0, y1, z), Point(x0, y0, z)])


def clip_to_panel(rectangle, panel):
    """*rectangle* (populator space) cut back to *panel*'s outline: a column over a splice stands on two panels.

    Returns the axis-aligned rectangle around the part inside the outline, or *rectangle* if the part is empty.
    """
    from timber_design_populator.beam_panel_joints.column_beam_joints import clip_convex

    outline = getattr(panel, "local_outline_a", None)
    if outline is None:
        return rectangle
    polygon = [(p[0], p[1]) for p in outline.points[:-1]]
    # the outline clipped by the (convex) rectangle: a piece of a subdivided panel need not be convex
    part = clip_convex(polygon, [(p[0], p[1]) for p in rectangle.points[:-1]])
    if len(part) < 3:
        return rectangle
    z = rectangle.points[0][2]
    x0, x1 = min(p[0] for p in part), max(p[0] for p in part)
    y0, y1 = min(p[1] for p in part), max(p[1] for p in part)
    return Polyline([Point(x0, y0, z), Point(x1, y0, z), Point(x1, y1, z), Point(x0, y1, z), Point(x0, y0, z)])


def _no_core(detail_set):
    return [FeatureApplicationError(None, None, "{}: the panel has no core layer to frame the column in.".format(type(detail_set).__name__))]


class ColumnBearingDetailSet(DetailAgentSet):
    """A column standing on, or under, a framed slab: a bearing pocket of solid blocking in the core, under the column.

    Expands into a :class:`~timber_design_populator.BearingFrameDetailAgent` on the core layer:
    trimmer joists either side of the column footprint, a header and a sill across the joists, and
    the pocket between them packed with bearing blocks.  The sheathing layers stay whole: the column
    bears on them, and they on the blocks.

    Parameters
    ----------
    margin : float, optional
        How far the pocket reaches past the column's footprint on each side.  Along the joists it
        is rounded up to a whole number of blocks.
    block_width : float, optional
        Unset: the populator's ``standard_beam_width``.
    frame_width : float, optional
        The width of the trimmers, header and sill.  Unset: the populator's ``standard_beam_width``.
    """

    FEATURE_TYPES = (BeamConnectionInterface,)

    def __init__(self, margin: float = 20.0, block_width: Optional[float] = None, frame_width: Optional[float] = None):
        super().__init__()
        self.margin = margin
        self.block_width = block_width
        self.frame_width = frame_width

    @property
    def __data__(self):
        return {"margin": self.margin, "block_width": self.block_width, "frame_width": self.frame_width}

    def expand(self, feature, panel, layer_tree, standard_beam_width=None):
        core = self.root_layer(layer_tree, LayerRole.CORE)
        if core is None:
            return [], _no_core(self)
        block = self.resolved_width(self.block_width, standard_beam_width)
        outline = feature.outline
        ys = [p[1] for p in outline.points]
        depth = max(ys) - min(ys) + 2.0 * self.margin
        offset_y = self.margin
        if block:
            offset_y += (math.ceil(depth / block - 1e-6) * block - depth) / 2.0  # a whole number of blocks along the joists
        rectangle = clip_to_panel(footprint_rectangle(outline, self.margin, offset_y), panel)
        frame_a, frame_b = frame_on_layer_faces(rectangle, core)
        agent = BearingFrameDetailAgent(
            frame_outline_a=frame_a,
            frame_outline_b=frame_b,
            boundary=project_to_layer_midplane(rectangle, core),
            block_width=self.block_width,
            header_width=self.frame_width,
            sill_width=self.frame_width,
            king_stud_width=self.frame_width,
            feature=feature,
            element_layers=[core.layer_path],
            trimming_layers=[core.layer_path],
        )
        return [agent], []


class ColumnJoistDetailSet(DetailAgentSet):
    """A column standing on, or under, a joist floor on built-up bearing joists: ganged joists, full span, under the column.

    Expands into a :class:`~timber_design_populator.BearingJoistDetailAgent` on the core layer: two
    or more joists side by side, centred under the column's footprint and together at least as wide
    as it grown by *margin*, running the full span in place of the regular joists there.  The
    sheathing layers stay whole: the column bears on them, and they on the joists.

    Parameters
    ----------
    margin : float, optional
        How far the bearing joists reach past the column's footprint on each side, across the joists.
    joist_width : float, optional
        The width of one bearing joist.  Unset: the populator's ``standard_beam_width``.
    min_count : int, optional
        The fewest bearing joists, however narrow the column.
    """

    FEATURE_TYPES = (BeamConnectionInterface,)

    def __init__(self, margin: float = 0.0, joist_width: Optional[float] = None, min_count: int = 2):
        super().__init__()
        self.margin = margin
        self.joist_width = joist_width
        self.min_count = int(round(min_count))

    @property
    def __data__(self):
        return {"margin": self.margin, "joist_width": self.joist_width, "min_count": self.min_count}

    def expand(self, feature, panel, layer_tree, standard_beam_width=None):
        core = self.root_layer(layer_tree, LayerRole.CORE)
        if core is None:
            return [], _no_core(self)
        band = clip_to_panel(footprint_rectangle(feature.outline, self.margin, 0.0), panel)
        agent = BearingJoistDetailAgent(
            band=project_to_layer_midplane(band, core),
            joist_width=self.joist_width,
            min_count=self.min_count,
            feature=feature,
            element_layers=[core.layer_path],
            trimming_layers=[core.layer_path],
        )
        return [agent], []


class ColumnPenetrationDetailSet(DetailAgentSet):
    """A column passing through a framed slab: a framed penetration in the core, and every layer cut around the column.

    Expands into a :class:`~timber_design_populator.VoidFramingDetailAgent` on the core layer
    (trimmers either side of the column, a header and a sill across the joists) and a
    :class:`~timber_design_populator.LayerCutDetailAgent` on each of the exterior, core and interior
    layers, all around the column's footprint grown by *clearance*.

    Parameters
    ----------
    clearance : float, optional
        The gap between the column and the slab on each side.
    frame_width : float, optional
        The width of the trimmers, header and sill.  Unset: the populator's ``standard_beam_width``.
    """

    FEATURE_TYPES = (BeamConnectionInterface,)
    CUT_ROLES = (LayerRole.EXTERIOR, LayerRole.CORE, LayerRole.INTERIOR)

    def __init__(self, clearance: float = 10.0, frame_width: Optional[float] = None):
        super().__init__()
        self.clearance = clearance
        self.frame_width = frame_width

    @property
    def __data__(self):
        return {"clearance": self.clearance, "frame_width": self.frame_width}

    def expand(self, feature, panel, layer_tree, standard_beam_width=None):
        core = self.root_layer(layer_tree, LayerRole.CORE)
        if core is None:
            return [], _no_core(self)
        rectangle = clip_to_panel(footprint_rectangle(feature.outline, self.clearance), panel)
        frame_a, frame_b = frame_on_layer_faces(rectangle, core)
        framing = VoidFramingDetailAgent(
            frame_outline_a=frame_a,
            frame_outline_b=frame_b,
            boundary=project_to_layer_midplane(rectangle, core),
            sill=True,
            header_width=self.frame_width,
            sill_width=self.frame_width,
            king_stud_width=self.frame_width,
            feature=feature,
            element_layers=[core.layer_path],
            trimming_layers=[core.layer_path],
        )
        cutting = [
            LayerCutDetailAgent(root.layer_path, outline_a=rectangle, cut_beams=root is not core, feature=feature)
            for root in (self.root_layer(layer_tree, role) for role in self.CUT_ROLES)
            if root is not None
        ]
        return [framing] + cutting, []
