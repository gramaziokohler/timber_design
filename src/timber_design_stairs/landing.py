"""Timber framing of landings: perimeter trimmers, joists and deck boards."""

from __future__ import annotations

import math

from compas.data import Data
from compas.geometry import Line
from compas_timber.connections import LButtJoint
from compas_timber.connections import TButtJoint
from compas_timber.elements import Beam

from .stringers import PartsResult
from .stringers import _tag


class LandingFrame(Data):
    """Framing of a flat landing.

    The trimmers run along the four edges of the landing. On edges where flights arrive or depart, the
    trimmer lies inside the landing area (under the deck nosing); on the other edges it lies outside, in
    line with housed stringers. Corners use :class:`~compas_timber.connections.LButtJoint`, joists use
    :class:`~compas_timber.connections.TButtJoint` into the trimmers along the landing's y edges.

    Parameters
    ----------
    trimmer_width : float, optional
        Trimmer width. Defaults to the stringer's side band (housed stringers) or 60.
    trimmer_height : float
        Trimmer height.
    joist_width, joist_height : float
        Joist section; joists are flush with the trimmers' top.
    joist_spacing : float
        Maximum spacing of the joists.
    board_width : float
        Maximum width of deck boards.
    deck_thickness : float, optional
        Deck board thickness. Defaults to the tread thickness.
    joist_mill_depth : float
        Depth of the joist housings in the trimmers.

    """

    TRIMMER = "landing_trimmer"
    JOIST = "landing_joist"
    BOARD = "landing_board"

    def __init__(
        self,
        trimmer_width=None,
        trimmer_height=200.0,
        joist_width=60.0,
        joist_height=160.0,
        joist_spacing=420.0,
        board_width=200.0,
        deck_thickness=None,
        joist_mill_depth=10.0,
        name=None,
    ):
        super(LandingFrame, self).__init__(name=name)
        self.trimmer_width = trimmer_width
        self.trimmer_height = trimmer_height
        self.joist_width = joist_width
        self.joist_height = joist_height
        self.joist_spacing = joist_spacing
        self.board_width = board_width
        self.deck_thickness = deck_thickness
        self.joist_mill_depth = joist_mill_depth

    @property
    def __data__(self):
        return {
            "trimmer_width": self.trimmer_width,
            "trimmer_height": self.trimmer_height,
            "joist_width": self.joist_width,
            "joist_height": self.joist_height,
            "joist_spacing": self.joist_spacing,
            "board_width": self.board_width,
            "deck_thickness": self.deck_thickness,
            "joist_mill_depth": self.joist_mill_depth,
        }

    def resolved_trimmer_width(self, side_band):
        if self.trimmer_width is not None:
            return self.trimmer_width
        return side_band if side_band > 0 else 60.0

    def build(self, landing, ctx):
        """Creates the framing of *landing*.

        Returns
        -------
        tuple(:class:`~timber_design_stairs.stringers.PartsResult`, dict)
            The parts, and the trimmers by edge name ('xmin', 'xmax', 'ymin', 'ymax').

        """
        result = PartsResult()
        local = landing.local
        bt = self.resolved_trimmer_width(ctx.side_band)
        ht = self.trimmer_height
        deck_t = ctx.deck_thickness
        z_top = landing.z - deck_t
        z_t = z_top - ht / 2.0
        outside_allowed = ctx.side_band > 0

        def offset(edge, sign_outward):
            inside = edge in landing.flight_edges or not outside_allowed
            return (-sign_outward if inside else sign_outward) * bt / 2.0

        xc_min = landing.xmin + offset("xmin", -1)
        xc_max = landing.xmax + offset("xmax", +1)
        yc_min = landing.ymin + offset("ymin", -1)
        yc_max = landing.ymax + offset("ymax", +1)

        def trimmer(a, b, edge):
            beam = Beam.from_centerline(Line(local.point(a[0], a[1], z_t), local.point(b[0], b[1], z_t)), width=bt, height=ht, z_vector=local.vector(0, 0, 1))
            return _tag(beam, self.TRIMMER, landing=landing.index, edge=edge)

        trimmers = {
            "ymin": trimmer((xc_min, yc_min), (xc_max, yc_min), "ymin"),
            "ymax": trimmer((xc_min, yc_max), (xc_max, yc_max), "ymax"),
            "xmin": trimmer((xc_min, yc_min), (xc_min, yc_max), "xmin"),
            "xmax": trimmer((xc_max, yc_min), (xc_max, yc_max), "xmax"),
        }
        result.beams.extend(trimmers.values())

        # corners: the trimmer on a flight edge stays continuous (cross), the other one butts into it
        for x_edge in ("xmin", "xmax"):
            for y_edge in ("ymin", "ymax"):
                if x_edge in landing.flight_edges and y_edge not in landing.flight_edges:
                    main, cross = trimmers[y_edge], trimmers[x_edge]
                else:
                    main, cross = trimmers[x_edge], trimmers[y_edge]
                result.joints.append(LButtJoint(main, cross))

        # joists between the ymin and ymax trimmers
        hj = self.joist_height
        z_j = z_top - hj / 2.0
        x_lo = xc_min + bt / 2.0
        x_hi = xc_max - bt / 2.0
        clear = x_hi - x_lo
        count = max(0, int(math.ceil(clear / self.joist_spacing)) - 1)
        for i in range(count):
            x = x_lo + clear * (i + 1) / (count + 1)
            line = Line(local.point(x, yc_min, z_j), local.point(x, yc_max, z_j))
            joist = _tag(Beam.from_centerline(line, width=self.joist_width, height=hj, z_vector=local.vector(0, 0, 1)), self.JOIST, landing=landing.index)
            result.beams.append(joist)
            result.joints.append(TButtJoint(joist, trimmers["ymin"], mill_depth=self.joist_mill_depth))
            result.joints.append(TButtJoint(joist, trimmers["ymax"], mill_depth=self.joist_mill_depth))

        # deck boards along x, the strip over the arriving flight overhangs its last riser
        overhang = ctx.nosing + ctx.riser_thickness
        lane = landing.arrival_lane
        cuts = sorted(set([landing.ymin, landing.ymax] + [v for v in lane if landing.ymin < v < landing.ymax]))
        z_d = landing.z - deck_t / 2.0
        for y0, y1 in zip(cuts[:-1], cuts[1:]):
            in_lane = lane[0] - 1e-6 <= y0 and y1 <= lane[1] + 1e-6
            x0 = landing.xmin - (overhang if in_lane else 0.0)
            count = int(math.ceil((y1 - y0) / self.board_width - 1e-9))
            step = (y1 - y0) / count
            for i in range(count):
                yc = y0 + step * (i + 0.5)
                line = Line(local.point(x0, yc, z_d), local.point(landing.xmax, yc, z_d))
                board = Beam.from_centerline(line, width=step, height=deck_t, z_vector=local.vector(0, 0, 1))
                result.beams.append(_tag(board, self.BOARD, landing=landing.index))
        return result, trimmers
