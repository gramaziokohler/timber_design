from __future__ import annotations

import math
from typing import Optional

from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polyline
from compas_timber.connections import TButtJoint

from timber_design_populator.connections_2d.beam2d import Beam2D
from timber_design_populator.connections_2d.connection_solver_2d import ConnectionSolver2D
from timber_design_populator.connections_2d.connection_solver_2d import aabb_overlap
from timber_design_populator.populator_agents.populator_agent import AgentBoundaryType
from timber_design_populator.populator_agents.populator_agent import PopulatorAgent
from timber_design_rules import CategoryRule


class BearingJoistDetailAgent(PopulatorAgent):
    """Gangs joists under a point load (e.g. a column) in a joist layer: a built-up bearing beam, full span.

    The column bears on two or more **bearing joists** side by side, centred under its footprint and
    together at least as wide as it.  They run the full span like the joists (they are extended to
    the layer's edge beams, as a trimmer is), so the load goes to the supports in a built-up beam
    instead of a pocket of blocking.  The regular joists they overlap are removed.  Nothing is cut
    or added across the joists: no header, sill or blocking.

    Parameters
    ----------
    band : :class:`~compas.geometry.Polyline`
        The area the column bears on (populator space, any height): the bearing joists cover its
        width across the joists, and start from its extent along them.
    joist_width : float, optional
        The width of one bearing joist.  Unset: the populator's ``standard_beam_width``.
    min_count : int, optional
        The fewest bearing joists, however narrow the column.
    feature, element_layers, trimming_layers, internal_joint_overrides, external_joint_overrides, composite_joint_overrides : optional
        See :class:`~timber_design_populator.PopulatorAgent`.  The element layer is the joist layer.
    """

    NAME = "BearingJoistDetailAgent"
    IS_DETAIL = True
    BEAM_CATEGORY_NAMES = ["bearing_joist"]
    EXTERNAL_JOINT_RULES = [
        CategoryRule(TButtJoint, "bearing_joist", "bottom_plate_beam", mill_depth=5.0),
        CategoryRule(TButtJoint, "bearing_joist", "top_plate_beam", mill_depth=5.0),
        CategoryRule(TButtJoint, "bearing_joist", "edge_stud"),
        CategoryRule(TButtJoint, "bearing_joist", "header", mill_depth=5.0),
        CategoryRule(TButtJoint, "bearing_joist", "sill", mill_depth=5.0),
    ]
    BOUNDARY_TYPE = AgentBoundaryType.NONE

    def __init__(
        self,
        band: Optional[Polyline] = None,
        joist_width: Optional[float] = None,
        min_count: int = 2,
        feature=None,
        element_layers=None,
        trimming_layers=None,
        internal_joint_overrides=None,
        external_joint_overrides=None,
        composite_joint_overrides=None,
        **kwargs,
    ):
        super().__init__(
            element_layers=element_layers,
            trimming_layers=trimming_layers,
            feature=feature,
            internal_joint_overrides=internal_joint_overrides,
            external_joint_overrides=external_joint_overrides,
            composite_joint_overrides=composite_joint_overrides,
            **kwargs,
        )
        self.band = band
        self.min_count = int(round(min_count))
        self.beam_widths["bearing_joist"] = joist_width

    @property
    def __data__(self):
        data = super().__data__
        data["band"] = self.band
        data["joist_width"] = self.beam_widths.get("bearing_joist")
        data["min_count"] = self.min_count
        return data

    def joist_lines(self, center_height):
        """The centerlines of the bearing joists, along the joists (y), over the band's extent, at *center_height*."""
        xs = [p[0] for p in self.band.points]
        ys = [p[1] for p in self.band.points]
        width = self.beam_width("bearing_joist")
        count = max(self.min_count, int(math.ceil((max(xs) - min(xs)) / width - 1e-6)))
        x_start = (min(xs) + max(xs)) / 2.0 - (count - 1) * width / 2.0
        return [Line(Point(x_start + i * width, min(ys), center_height), Point(x_start + i * width, max(ys), center_height)) for i in range(count)]

    def generate_elements_for_layer(self, layer):
        elements = [self.beam_from_category(line, "bearing_joist", layer=layer, name="bearing_joist") for line in self.joist_lines(layer.center_height)]
        return elements, None

    def compute_outline_for_layer(self, layer):
        return None

    def extend_elements(self, boundary_outlines, layer) -> None:
        """Run the bearing joists the full span, to the boundaries either side, like trimmer joists."""
        for beam in self.elements_for_layer(layer):
            ConnectionSolver2D.extend_beam_to_polylines(beam, boundary_outlines)

    def cull_beam(self, beam: Beam2D) -> bool:
        """Remove the regular joists the bearing joists take the place of, and another column's bearing joists on the same line.

        Bearing joists run the full span, so two columns on one joist line of a panel would each lay
        the same joists.  The populator culls agent by agent, so the first agent's joists stay and
        the others' overlapping ones go.
        """
        category = beam.attributes.get("category")
        own = self.elements_for_layer(beam.parent)
        if category == "stud":
            return any(aabb_overlap(joist, beam) for joist in own)
        if category == "bearing_joist":
            return any(_overlap(joist, beam) for joist in own)
        return False


def _overlap(a, b, tolerance=1.0):
    """Whether the AABBs of *a* and *b* overlap by more than *tolerance* both ways (touching is not overlapping)."""
    if not (a.aabb and b.aabb):
        return False
    x = min(a.aabb.xmax, b.aabb.xmax) - max(a.aabb.xmin, b.aabb.xmin)
    y = min(a.aabb.ymax, b.aabb.ymax) - max(a.aabb.ymin, b.aabb.ymin)
    return x > tolerance and y > tolerance
