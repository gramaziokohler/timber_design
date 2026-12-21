from __future__ import annotations

from typing import Optional

from compas.geometry import Line
from compas.geometry import Point
from compas_timber.connections import TButtJoint

from timber_design_populator.populator_agents.void_framing_detail_agent import VoidFramingDetailAgent
from timber_design_populator.populator_agents.void_geometry import frame_rectangle
from timber_design_rules import CategoryRule


class BearingFrameDetailAgent(VoidFramingDetailAgent):
    """Frames a bearing pocket under a point load (e.g. a column) in a joist layer, and fills it with solid blocking.

    The frame is that of a :class:`~timber_design_populator.VoidFramingDetailAgent` with a sill:
    trimmer joists (``king_stud``) either side, running the full span like the joists, and a
    header and sill between them.  Joists inside the pocket are cut and T-butt into the header and
    sill.  The pocket itself is packed with **bearing blocks**: solid timber pieces running between
    the trimmers, side by side, so the load passes through the layer in solid wood rather than
    through the sheathing alone.

    Parameters
    ----------
    block_width : float, optional
        The width of one bearing block.  Unset: the populator's ``standard_beam_width``.  The
        pocket should be a whole number of blocks deep (along the joists); the blocks are spread
        evenly over it otherwise, overlapping a little.
    frame_outline_a, frame_outline_b, boundary, header_width, sill_width, king_stud_width, ... : optional
        See :class:`~timber_design_populator.VoidFramingDetailAgent`.  ``sill`` is always on.
    """

    NAME = "BearingFrameDetailAgent"
    BEAM_CATEGORY_NAMES = VoidFramingDetailAgent.BEAM_CATEGORY_NAMES + ["bearing_block"]
    INTERNAL_JOINT_RULES = VoidFramingDetailAgent.INTERNAL_JOINT_RULES + [
        CategoryRule(TButtJoint, "bearing_block", "king_stud"),
    ]

    def __init__(self, block_width: Optional[float] = None, **kwargs):
        kwargs["sill"] = True
        super().__init__(**kwargs)
        self.beam_widths["bearing_block"] = block_width

    @property
    def __data__(self):
        data = super().__data__
        data.pop("sill", None)
        data["block_width"] = self.beam_widths.get("bearing_block")
        return data

    def generate_elements_for_layer(self, layer):
        elements, boundary = super().generate_elements_for_layer(layer)
        rectangle = frame_rectangle(self.frame_outline_a, self.frame_outline_b, layer.center_height)
        xs = [p[0] for p in rectangle.points]
        ys = [p[1] for p in rectangle.points]
        x_min, x_max, y_min, y_max = min(xs), max(xs), min(ys), max(ys)
        width = self.beam_width("bearing_block")
        count = max(1, int(round((y_max - y_min) / width)))
        step = (y_max - y_min - width) / (count - 1) if count > 1 else 0.0
        king = self.beam_width("king_stud")
        # each block runs between the trimmers' centerlines; the T-butt cuts it back to their faces
        for index in range(count):
            y = y_min + width / 2.0 + index * step if count > 1 else (y_min + y_max) / 2.0
            line = Line(Point(x_min - king / 2.0, y, layer.center_height), Point(x_max + king / 2.0, y, layer.center_height))
            elements.append(self.beam_from_category(line, "bearing_block", layer=layer, name="bearing_block"))
        return elements, boundary
