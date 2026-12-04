"""Newel posts and handrails."""

from __future__ import annotations

import math

from compas.data import Data
from compas.geometry import Line
from compas.geometry import Point
from compas_timber.connections import TButtJoint
from compas_timber.connections import TTenonMortiseJoint
from compas_timber.connections import XNotchJoint
from compas_timber.elements import Beam

from ._geometry import LocalFrame
from ._geometry import boxes_overlap
from .layout import LEFT
from .layout import RIGHT
from .stringers import PartsResult
from .stringers import _tag


class Balustrade(Data):
    """Newel posts at the ends of each flight and at landing corners, joined by handrails.

    Newels stand outside the clear width. With housed stringers they overlap the stringer's outer face by
    *notch_depth* and are notched over it (:class:`~compas_timber.connections.XNotchJoint`); at landings they
    are notched over the outer trimmers in the same way and run down to the stair's base level. Handrails
    follow the nosing line along flights and run level along landings; they are joined to the newels with
    :class:`~compas_timber.connections.TTenonMortiseJoint` (or a housed butt joint).

    Parameters
    ----------
    sides : tuple of str
        'left' and/or 'right' (seen walking up).
    newel_size : float
        Square newel section.
    notch_depth : float
        Overlap of newels with housed stringers and outer landing trimmers.
    newel_overrun : float
        Length of the newel above the top of the handrail.
    handrail_width, handrail_height_section : float
        Handrail section.
    handrail_height : float, optional
        Height of the handrail's top above the nosing line / landing. Defaults to the middle of the rules' range.
    rail_joint : str
        'tenon' or 'butt'.

    """

    NEWEL = "newel"
    HANDRAIL = "handrail"

    def __init__(
        self,
        sides=(LEFT, RIGHT),
        newel_size=100.0,
        notch_depth=20.0,
        newel_overrun=100.0,
        handrail_width=60.0,
        handrail_height_section=60.0,
        handrail_height=None,
        rail_joint="tenon",
        name=None,
    ):
        super(Balustrade, self).__init__(name=name)
        for side in sides:
            if side not in (LEFT, RIGHT):
                raise ValueError("Unknown balustrade side {!r}".format(side))
        if rail_joint not in ("tenon", "butt"):
            raise ValueError("rail_joint must be 'tenon' or 'butt', got {!r}".format(rail_joint))
        self.sides = tuple(sides)
        self.newel_size = newel_size
        self.notch_depth = notch_depth
        self.newel_overrun = newel_overrun
        self.handrail_width = handrail_width
        self.handrail_height_section = handrail_height_section
        self.handrail_height = handrail_height
        self.rail_joint = rail_joint

    @property
    def __data__(self):
        return {
            "sides": list(self.sides),
            "newel_size": self.newel_size,
            "notch_depth": self.notch_depth,
            "newel_overrun": self.newel_overrun,
            "handrail_width": self.handrail_width,
            "handrail_height_section": self.handrail_height_section,
            "handrail_height": self.handrail_height,
            "rail_joint": self.rail_joint,
        }

    def resolved_handrail_height(self, rules):
        return self.handrail_height if self.handrail_height is not None else rules.handrail_height_default

    def newel_offset(self, side_band):
        """Distance from the clear edge to the newel centre line."""
        if side_band > 0:
            return side_band + self.newel_size / 2.0 - self.notch_depth
        return self.newel_size / 2.0

    # ------------------------------------------------------------------

    def build(self, geometry, ctx, notch_candidates):
        """Creates newels and handrails.

        Parameters
        ----------
        geometry : :class:`~timber_design_stairs.StairGeometry`
        ctx : :class:`~timber_design_stairs.stair.BuildContext`
        notch_candidates : list of :class:`~compas_timber.elements.Beam`
            Beams newels are notched over where they overlap (stringers, landing trimmers).

        Returns
        -------
        :class:`~timber_design_stairs.stringers.PartsResult`

        """
        result = PartsResult()
        stair_local = LocalFrame(ctx.frame)
        h = self.resolved_handrail_height(ctx.rules)
        hh = self.handrail_height_section
        flights = geometry.flights
        landings = {landing.index: landing for landing in geometry.landings}
        last = len(flights) - 1

        for side in self.sides:
            nodes = geometry.rail_paths[side]
            rails = []  # (rail beam, node_a index, node_b index)
            top_z = {i: -math.inf for i in range(len(nodes))}  # stair-local z of handrail top at each node

            for i in range(len(nodes) - 1):
                a, b = nodes[i], nodes[i + 1]
                flight = self._shared_flight(a, b, flights)
                if flight is not None:
                    pa, za = self._rail_point(flight, stair_local, a, h, hh, ctx)
                    pb, zb = self._rail_point(flight, stair_local, b, h, hh, ctx)
                else:
                    landing = landings[a.landing if a.landing is not None else b.landing]
                    za = zb = landing.z + h
                    pa = stair_local.point(a.x, a.y, za - hh / 2.0)
                    pb = stair_local.point(b.x, b.y, zb - hh / 2.0)
                top_z[i] = max(top_z[i], za)
                top_z[i + 1] = max(top_z[i + 1], zb)
                line = Line(pa, pb)
                direction = line.direction.unitized()
                up = stair_local.vector(0, 0, 1)
                z_vector = (up - direction * up.dot(direction)).unitized()
                rail = Beam.from_centerline(line, width=self.handrail_width, height=hh, z_vector=z_vector)
                rails.append((_tag(rail, self.HANDRAIL, side=side, flight=flight.index if flight else None), i, i + 1))

            newels = []
            for i, node in enumerate(nodes):
                z_bottom = self._newel_bottom(node, last, flights, stair_local, notch_candidates)
                z_top = top_z[i] + self.newel_overrun
                line = Line(stair_local.point(node.x, node.y, z_bottom), stair_local.point(node.x, node.y, z_top))
                newel = Beam.from_centerline(line, width=self.newel_size, height=self.newel_size, z_vector=stair_local.vector(1, 0, 0))
                newels.append(_tag(newel, self.NEWEL, side=side, roles=[list(r) for r in node.roles], landing=node.landing))

            for rail, ia, ib in rails:
                for newel in (newels[ia], newels[ib]):
                    if self.rail_joint == "tenon":
                        result.joints.append(TTenonMortiseJoint(rail, newel))
                    else:
                        result.joints.append(TButtJoint(rail, newel, mill_depth=10.0))

            result.beams.extend(newels)
            result.beams.extend(r for r, _, _ in rails)
        return result

    def notch_joints(self, newels, candidates):
        """XNotch joints for every newel whose blank overlaps one of *candidates*.

        Call after the other joints were processed, so that blank extensions (e.g. of landing trimmers) are known.

        """
        joints = []
        for newel in newels:
            for other in candidates:
                if boxes_overlap(newel.blank, other.blank, tolerance=0.5):
                    joints.append(XNotchJoint(newel, other))
        return joints

    # helpers -----------------------------------------------------------

    @staticmethod
    def _shared_flight(a, b, flights):
        for flight in flights:
            if a.has_role("bottom", flight.index) and b.has_role("top", flight.index):
                return flight
        return None

    @staticmethod
    def _rail_point(flight, stair_local, node, h, hh, ctx):
        """Centre line point of a sloped rail above *node*, and the stair-local z of the rail's top there."""
        world = stair_local.point(node.x, node.y, 0.0)
        local = flight.frame.to_local_coordinates(world)
        a = flight.slope
        z_top_local = flight.nosing_z(local[0], ctx.nosing) + h
        z_center_local = z_top_local - hh / (2.0 * math.cos(a))
        point = flight.point(local[0], local[1], z_center_local)
        top_world = flight.point(local[0], local[1], z_top_local)
        return point, ctx.frame.to_local_coordinates(top_world)[2]

    def _newel_bottom(self, node, last, flights, stair_local, candidates):
        """Stair-local z of the newel's foot: the stair base, or just below the stringer for the top newel."""
        if node.landing is not None or not node.has_role("top", last):
            return 0.0
        flight = flights[last]
        lowest = flight.rise
        half = self.newel_size / 2.0
        for beam in candidates:
            if beam.attributes.get("flight") != last or beam.attributes.get("category") != "stringer":
                continue
            down = -beam.frame.zaxis * (beam.height / 2.0)
            line = beam.centerline
            p0 = flight.frame.to_local_coordinates(Point(*(line.start + down)))
            p1 = flight.frame.to_local_coordinates(Point(*(line.end + down)))
            node_local = flight.frame.to_local_coordinates(stair_local.point(node.x, node.y, 0.0))
            for x in (node_local[0] - half, node_local[0] + half):
                t = (x - p0[0]) / (p1[0] - p0[0])
                lowest = min(lowest, p0[2] + t * (p1[2] - p0[2]))
        return _stair_z(stair_local, flight, lowest) - 20.0


def _stair_z(stair_local, flight, z_local):
    """Converts a flight-local z to stair-local z."""
    return stair_local.frame.to_local_coordinates(flight.point(0, 0, z_local))[2]
