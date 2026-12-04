"""Step solving and plan layouts of stairs.

Coordinate conventions (all lengths in mm)
------------------------------------------
* **Stair frame**: origin at floor level, at the front face of the first riser, on the *right* edge of the
  clear walking width. x points in walking direction, y to the left across the width, z up.
* **Flight frame**: the same convention for each flight; its origin lies at the flight's base level
  (floor or landing top), at the front face of its first riser, on its right clear edge.

A flight of *n* risers has *n - 1* treads: its last riser leads onto a landing or the upper floor.
Tread *j* (1-based) has its top at ``j * R`` and its front (nosing) edge at ``(j - 1) * G - nosing``.
Riser *j* has its front face at ``(j - 1) * G``.

"""

from __future__ import annotations

import math

from compas.data import Data
from compas.geometry import Frame
from compas.geometry import Vector

from ._geometry import LocalFrame

LEFT = "left"
RIGHT = "right"


def solve_steps(total_rise, rules, riser_count=None, going=None):
    """Finds the riser count, riser height and going for a total rise.

    Among all riser counts that keep the riser height within the rules, the one whose step length
    ``2R + G`` gets closest to the target is chosen (ties go to the riser closest to ``rules.riser_target``).
    The going follows from the step length rule unless it is given.

    Parameters
    ----------
    total_rise : float
        Floor to floor height.
    rules : :class:`~timber_design_stairs.StairRules`
        The rules to satisfy.
    riser_count : int, optional
        Force the number of risers.
    going : float, optional
        Force the going.

    Returns
    -------
    tuple(int, float, float)
        Riser count, riser height and going. The result may still violate the rules when no compliant
        solution exists; use :meth:`StairRules.check` to find out.

    """
    if total_rise <= 0:
        raise ValueError("total_rise must be positive, got {}".format(total_rise))

    def _going_for(r):
        if going is not None:
            return float(going)
        g = rules.step_length_target - 2.0 * r
        return min(max(g, rules.going_min), rules.going_max)

    if riser_count is not None:
        n = int(riser_count)
        if n < 2:
            raise ValueError("A stair needs at least 2 risers, got {}".format(n))
        r = total_rise / n
        return n, r, _going_for(r)

    n_low = max(2, int(math.ceil(total_rise / rules.riser_max - 1e-9)))
    n_high = max(n_low, int(math.floor(total_rise / rules.riser_min + 1e-9)))
    best = None
    for n in range(n_low, n_high + 1):
        r = total_rise / n
        g = _going_for(r)
        score = (round(abs(rules.step_length(r, g) - rules.step_length_target), 3), abs(r - rules.riser_target))
        if best is None or score < best[0]:
            best = (score, n, r, g)
    _, n, r, g = best
    return n, r, g


class Flight(object):
    """A straight run of steps between two levels.

    Parameters
    ----------
    index : int
        Position of the flight in the stair.
    frame : :class:`~compas.geometry.Frame`
        Flight frame in world coordinates (see module docstring).
    riser_count : int
        Number of risers of this flight, including the one leading onto the landing or upper floor.
    riser, going, width : float
        Riser height, going and clear width.
    run_end : float
        Local x of the end of the flight: the back face of the last riser (landing edge or floor edge).

    Attributes
    ----------
    landing_before, landing_after : :class:`Landing` or None
        The landing the flight starts from or arrives on. None means floor.

    """

    def __init__(self, index, frame, riser_count, riser, going, width, run_end):
        self.index = index
        self.frame = frame
        self.riser_count = riser_count
        self.riser = riser
        self.going = going
        self.width = width
        self.run_end = run_end
        self.landing_before = None
        self.landing_after = None
        self.local = LocalFrame(frame)

    def __repr__(self):
        return "Flight({}, risers={}, R={:.1f}, G={:.1f})".format(self.index, self.riser_count, self.riser, self.going)

    @property
    def tread_count(self):
        return self.riser_count - 1

    @property
    def slope(self):
        """Pitch angle in radians."""
        return math.atan2(self.riser, self.going)

    @property
    def rise(self):
        return self.riser_count * self.riser

    def nosing_z(self, x, nosing):
        """Local z of the nosing line (through the front top edges of the treads) at local x."""
        return self.riser + (x + nosing) * self.riser / self.going

    def point(self, x, y, z):
        return self.local.point(x, y, z)

    def vector(self, x, y, z):
        return self.local.vector(x, y, z)


class Landing(object):
    """A flat, rectangular landing between two flights.

    The clear landing area is the axis aligned rectangle ``[xmin, xmax] x [ymin, ymax]`` in stair coordinates
    at height *z* (top of deck).

    Parameters
    ----------
    index : int
    stair_frame : :class:`~compas.geometry.Frame`
    xmin, xmax, ymin, ymax, z : float
    flight_edges : set of str
        The edges ('xmin', 'xmax', 'ymin', 'ymax') flights arrive at or depart from.
    walking_length : float
        Length of the landing in walking direction (for rule checks).
    arrival_lane : tuple(float, float)
        Interval along the arrival edge occupied by the arriving flight's clear width.

    """

    def __init__(self, index, stair_frame, xmin, xmax, ymin, ymax, z, flight_edges, walking_length, arrival_edge, arrival_lane):
        self.index = index
        self.stair_frame = stair_frame
        self.local = LocalFrame(stair_frame)
        self.xmin, self.xmax, self.ymin, self.ymax = xmin, xmax, ymin, ymax
        self.z = z
        self.flight_edges = set(flight_edges)
        self.walking_length = walking_length
        self.arrival_edge = arrival_edge
        self.arrival_lane = arrival_lane
        self.flight_in = None
        self.flight_out = None

    def __repr__(self):
        return "Landing({}, x=[{:.0f}, {:.0f}], y=[{:.0f}, {:.0f}], z={:.0f})".format(self.index, self.xmin, self.xmax, self.ymin, self.ymax, self.z)

    def contains_xy(self, x, y, tolerance=1e-3):
        return self.xmin - tolerance <= x <= self.xmax + tolerance and self.ymin - tolerance <= y <= self.ymax + tolerance


class RailNode(object):
    """A newel post position along a balustrade side, in stair plan coordinates.

    Parameters
    ----------
    x, y : float
        Plan position of the newel centre.
    roles : list of tuple(str, int)
        ``("bottom", i)`` / ``("top", i)`` when the newel terminates flight *i*.
    landing : int, optional
        Index of the landing the node belongs to (landing corner nodes).

    """

    def __init__(self, x, y, roles=None, landing=None):
        self.x = x
        self.y = y
        self.roles = list(roles or [])
        self.landing = landing

    def __repr__(self):
        return "RailNode({:.0f}, {:.0f}, {})".format(self.x, self.y, self.roles)

    def has_role(self, role, flight_index):
        return (role, flight_index) in self.roles


class StairGeometry(object):
    """The solved geometry of a stair: riser data, flights, landings and balustrade rail nodes."""

    def __init__(self, riser_count, riser, going, flights, landings, rail_paths):
        self.riser_count = riser_count
        self.riser = riser
        self.going = going
        self.flights = flights
        self.landings = landings
        self.rail_paths = rail_paths


class LayoutContext(object):
    """Dimensions a layout needs from the stair.

    Parameters
    ----------
    frame : Frame
    riser_count, riser, going, width : float
    riser_thickness : float
        Effective riser thickness (0 for open risers).
    side_band : float
        Width of the structure outside the clear width on each side (housed stringers), 0 otherwise.
    newel_offset : float
        Distance from the clear edge to the newel centre line.
    newel_size : float
    nosing, end_margin : float
    deck_thickness : float

    """

    def __init__(self, frame, riser_count, riser, going, width, riser_thickness, side_band, newel_offset, newel_size, nosing, end_margin, deck_thickness):
        self.frame = frame
        self.riser_count = riser_count
        self.riser = riser
        self.going = going
        self.width = width
        self.riser_thickness = riser_thickness
        self.side_band = side_band
        self.newel_offset = newel_offset
        self.newel_size = newel_size
        self.nosing = nosing
        self.end_margin = end_margin
        self.deck_thickness = deck_thickness

    def run_end(self, n):
        return (n - 1) * self.going + self.riser_thickness


# ----------------------------------------------------------------------
# layouts
# ----------------------------------------------------------------------


class StairLayout(Data):
    """Base class of plan layouts."""

    def __init__(self, name=None):
        super(StairLayout, self).__init__(name=name)

    @property
    def __data__(self):
        return {}

    def compute(self, ctx):
        """Returns :class:`StairGeometry` for the given :class:`LayoutContext`."""
        raise NotImplementedError

    # helpers -----------------------------------------------------------

    @staticmethod
    def _flight(ctx, index, center_start, direction, n, z):
        """Creates a flight from the plan midpoint of its first riser line and its walking direction."""
        walk = Vector(direction[0], direction[1], 0.0).unitized()
        left = Vector(-walk.y, walk.x, 0.0)
        local = LocalFrame(ctx.frame)
        origin_xy = (center_start[0] - left.x * ctx.width / 2.0, center_start[1] - left.y * ctx.width / 2.0)
        origin = local.point(origin_xy[0], origin_xy[1], z)
        frame = Frame(origin, local.vector(walk.x, walk.y, 0.0), local.vector(left.x, left.y, 0.0))
        return Flight(index, frame, n, ctx.riser, ctx.going, ctx.width, ctx.run_end(n))

    @staticmethod
    def _split(n, split):
        n1 = split if split is not None else n // 2
        if n1 < 2 or n - n1 < 2:
            raise ValueError("Cannot split {} risers into flights of {} and {}: each flight needs at least 2 risers.".format(n, n1, n - n1))
        return n1, n - n1


class StraightLayout(StairLayout):
    """A single straight flight."""

    def compute(self, ctx):
        n, w, e, nw = ctx.riser_count, ctx.width, ctx.newel_offset, ctx.newel_size
        flight = self._flight(ctx, 0, (0.0, w / 2.0), (1.0, 0.0), n, 0.0)
        x_top = ctx.run_end(n)
        paths = {
            RIGHT: [RailNode(nw / 2.0, -e, [("bottom", 0)]), RailNode(x_top - nw / 2.0, -e, [("top", 0)])],
            LEFT: [RailNode(nw / 2.0, w + e, [("bottom", 0)]), RailNode(x_top - nw / 2.0, w + e, [("top", 0)])],
        }
        return StairGeometry(n, ctx.riser, ctx.going, [flight], [], paths)


class _TurningLayout(StairLayout):
    def __init__(self, turn=LEFT, split=None, name=None):
        super(_TurningLayout, self).__init__(name=name)
        if turn not in (LEFT, RIGHT):
            raise ValueError("turn must be 'left' or 'right', got {!r}".format(turn))
        self.turn = turn
        self.split = split

    @property
    def __data__(self):
        return {"turn": self.turn, "split": self.split}

    def _left_turn_plan(self, ctx, n1, n2):
        """Returns (flight specs, landing spec, paths) of the left-turning variant in stair plan coordinates."""
        raise NotImplementedError

    def compute(self, ctx):
        n1, n2 = self._split(ctx.riser_count, self.split)
        flight_specs, landing_spec, paths = self._left_turn_plan(ctx, n1, n2)
        w = ctx.width

        if self.turn == RIGHT:
            # mirror about the centre line of the first flight: y -> w - y, left <-> right
            flight_specs = [((c[0], w - c[1]), (d[0], -d[1]), n, z) for (c, d, n, z) in flight_specs]
            xmin, xmax, ymin, ymax, edges, walking_length, arrival_lane = landing_spec
            swap = {"ymin": "ymax", "ymax": "ymin"}
            edges = set(swap.get(edge, edge) for edge in edges)
            landing_spec = (xmin, xmax, w - ymax, w - ymin, edges, walking_length, (w - arrival_lane[1], w - arrival_lane[0]))
            mirrored = {}
            for side, nodes in paths.items():
                other = LEFT if side == RIGHT else RIGHT
                mirrored[other] = [RailNode(node.x, w - node.y, node.roles, node.landing) for node in nodes]
            paths = mirrored

        flights = [self._flight(ctx, i, *spec) for i, spec in enumerate(flight_specs)]
        xmin, xmax, ymin, ymax, edges, walking_length, arrival_lane = landing_spec
        landing = Landing(0, ctx.frame, xmin, xmax, ymin, ymax, flights[0].rise, edges, walking_length, "xmin", arrival_lane)
        landing.flight_in, landing.flight_out = flights
        flights[0].landing_after = landing
        flights[1].landing_before = landing
        return StairGeometry(ctx.riser_count, ctx.riser, ctx.going, flights, [landing], paths)


class LLayout(_TurningLayout):
    """Two flights at right angles joined by a quarter landing.

    Parameters
    ----------
    turn : str
        'left' or 'right': the direction of the turn when walking up.
    split : int, optional
        Number of risers of the first flight (the step onto the landing included). Defaults to half.

    """

    def _left_turn_plan(self, ctx, n1, n2):
        w, e, nw, band = ctx.width, ctx.newel_offset, ctx.newel_size, ctx.side_band
        L1 = ctx.run_end(n1)
        z1 = n1 * ctx.riser
        # with stringers outside the clear width, the second flight must start beyond the first flight's inner stringer
        delta = band + ctx.nosing + ctx.end_margin if band > 0 else 0.0
        y0 = w + delta  # first riser line of flight 2
        flights = [((0.0, w / 2.0), (1.0, 0.0), n1, 0.0), ((L1 + w / 2.0, y0), (0.0, 1.0), n2, z1)]
        landing = (L1, L1 + w, 0.0, y0, {"xmin", "ymax"}, w, (0.0, w))
        x_top1 = ctx.run_end(n1)
        x_top2 = ctx.run_end(n2)
        corner = RailNode(L1 + w + e, -e, [], landing=0)
        paths = {
            RIGHT: [
                RailNode(nw / 2.0, -e, [("bottom", 0)]),
                RailNode(x_top1 - nw / 2.0, -e, [("top", 0)], landing=0),
                corner,
                RailNode(L1 + w + e, y0 + nw / 2.0, [("bottom", 1)], landing=0),
                RailNode(L1 + w + e, y0 + x_top2 - nw / 2.0, [("top", 1)]),
            ],
            LEFT: [
                RailNode(nw / 2.0, w + e, [("bottom", 0)]),
                RailNode(L1 - e, w + e, [("top", 0), ("bottom", 1)], landing=0),
                RailNode(L1 - e, y0 + x_top2 - nw / 2.0, [("top", 1)]),
            ],
        }
        return flights, landing, paths


class ULayout(_TurningLayout):
    """Two parallel flights in opposite directions joined by a half landing.

    Parameters
    ----------
    turn : str
        'left' or 'right': the direction of the turn when walking up.
    split : int, optional
        Number of risers of the first flight (the step onto the landing included). Defaults to half.
    gap : float, optional
        Clear distance between the two flights (stairwell). Defaults to the minimum that fits stringers and newels.
    landing_depth : float, optional
        Length of the landing in the first flight's walking direction. Defaults to the clear width.

    """

    def __init__(self, turn=LEFT, split=None, gap=None, landing_depth=None, name=None):
        super(ULayout, self).__init__(turn=turn, split=split, name=name)
        self.gap = gap
        self.landing_depth = landing_depth

    @property
    def __data__(self):
        return {"turn": self.turn, "split": self.split, "gap": self.gap, "landing_depth": self.landing_depth}

    def min_gap(self, ctx):
        return max(2.0 * ctx.newel_offset + ctx.newel_size, 2.0 * ctx.side_band) + 20.0

    def _left_turn_plan(self, ctx, n1, n2):
        w, e, nw = ctx.width, ctx.newel_offset, ctx.newel_size
        gap = self.gap if self.gap is not None else self.min_gap(ctx)
        if gap < self.min_gap(ctx) - 1e-6:
            raise ValueError("ULayout gap {:.1f} is smaller than the {:.1f} needed for stringers and newels.".format(gap, self.min_gap(ctx)))
        depth = self.landing_depth if self.landing_depth is not None else w
        L1 = ctx.run_end(n1)
        z1 = n1 * ctx.riser
        y_far = 2.0 * w + gap
        flights = [((0.0, w / 2.0), (1.0, 0.0), n1, 0.0), ((L1, w + gap + w / 2.0), (-1.0, 0.0), n2, z1)]
        landing = (L1, L1 + depth, 0.0, y_far, {"xmin"}, depth, (0.0, w))
        x_top1 = ctx.run_end(n1)
        x_top2 = ctx.run_end(n2)
        paths = {
            RIGHT: [
                RailNode(nw / 2.0, -e, [("bottom", 0)]),
                RailNode(x_top1 - nw / 2.0, -e, [("top", 0)], landing=0),
                RailNode(L1 + depth + e, -e, [], landing=0),
                RailNode(L1 + depth + e, y_far + e, [], landing=0),
                RailNode(L1 - nw / 2.0, y_far + e, [("bottom", 1)], landing=0),
                RailNode(L1 - x_top2 + nw / 2.0, y_far + e, [("top", 1)]),
            ],
            LEFT: [
                RailNode(nw / 2.0, w + e, [("bottom", 0)]),
                RailNode(x_top1 - nw / 2.0, w + e, [("top", 0)], landing=0),
                RailNode(L1 - nw / 2.0, w + gap - e, [("bottom", 1)], landing=0),
                RailNode(L1 - x_top2 + nw / 2.0, w + gap - e, [("top", 1)]),
            ],
        }
        return flights, landing, paths
