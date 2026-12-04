"""Stringer (runner) systems: they create the stringers, treads and risers of one flight."""

from __future__ import annotations

import math

from compas.data import Data
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Plane
from compas_timber.connections import TButtJoint
from compas_timber.elements import Beam
from compas_timber.fabrication import BirdsMouth
from compas_timber.fabrication import JackRafterCut
from compas_timber.fabrication import Pocket

from ._geometry import box_polyhedron
from ._geometry import ceil_to
from ._geometry import free


class PartsResult(object):
    """Parts created by a sub-system of the stair.

    Attributes
    ----------
    beams : list of :class:`~compas_timber.elements.Beam`
    joints : list of :class:`~compas_timber.connections.Joint`
    deferred_features : list of tuple(Beam, callable)
        Free features, created after ``process_joinery`` so that their parameters refer to the final blanks.
    warnings : list of str
        Construction problems (not rule violations), e.g. a stringer that is too shallow.

    """

    def __init__(self):
        self.beams = []
        self.joints = []
        self.deferred_features = []
        self.warnings = []

    def extend(self, other):
        self.beams.extend(other.beams)
        self.joints.extend(other.joints)
        self.deferred_features.extend(other.deferred_features)
        self.warnings.extend(other.warnings)


def _tag(beam, category, **attributes):
    beam.attributes["category"] = category
    beam.attributes.update(attributes)
    return beam


def _cross_beam(flight, x_min, x_max, z_min, z_max, y_start, y_end, category, **attributes):
    """A beam spanning across the flight (tread or riser) with a rectangular x/z cross-section."""
    xc = 0.5 * (x_min + x_max)
    zc = 0.5 * (z_min + z_max)
    line = Line(flight.point(xc, y_start, zc), flight.point(xc, y_end, zc))
    beam = Beam.from_centerline(line, width=x_max - x_min, height=z_max - z_min, z_vector=flight.vector(0, 0, 1))
    return _tag(beam, category, flight=flight.index, **attributes)


def _plumb_cut(flight, beam, x, keep_positive=True):
    """Free JackRafterCut along the plumb plane at local *x*. The plane normal points to the removed side."""
    normal = flight.vector(-1 if keep_positive else 1, 0, 0)
    plane = Plane(flight.point(x, 0, 0), normal)
    return lambda: [free(JackRafterCut.from_plane_and_beam(plane, beam, ref_side_index=_ref_side_facing(beam, normal)))]


def _level_cut(flight, beam, z):
    """Free JackRafterCut along the level plane at local *z*, removing everything below."""
    normal = flight.vector(0, 0, -1)
    plane = Plane(flight.point(0, 0, z), normal)
    return lambda: [free(JackRafterCut.from_plane_and_beam(plane, beam, ref_side_index=_ref_side_facing(beam, -normal)))]


def _ref_side_facing(beam, direction):
    """Index of the long ref side whose normal is closest to *direction*."""
    return max(range(4), key=lambda i: beam.ref_sides[i].normal.dot(direction))


class StringerSystem(Data):
    """Base class of stringer systems.

    Parameters
    ----------
    thickness : float
        Stringer thickness (beam width).
    depth : float, optional
        Stringer depth perpendicular to the pitch. Computed from the step geometry when omitted.
    end_margin : float
        Extra stringer length beyond the first nosing.

    """

    #: Category names used for the created beams.
    STRINGER = "stringer"
    TREAD = "tread"
    RISER = "riser"

    def __init__(self, thickness=60.0, depth=None, end_margin=20.0, name=None):
        super(StringerSystem, self).__init__(name=name)
        self.thickness = thickness
        self.depth = depth
        self.end_margin = end_margin

    @property
    def __data__(self):
        return {"thickness": self.thickness, "depth": self.depth, "end_margin": self.end_margin}

    @property
    def side_band(self):
        """Width of the structure outside the clear width on each side."""
        return 0.0

    @property
    def supports_newel_notch(self):
        """Whether newels are notched over the outside of the stringers."""
        return self.side_band > 0

    def build(self, flight, ctx):
        """Creates the parts of one flight.

        Parameters
        ----------
        flight : :class:`~timber_design_stairs.Flight`
        ctx : :class:`~timber_design_stairs.stair.BuildContext`

        Returns
        -------
        :class:`PartsResult`

        """
        raise NotImplementedError

    # shared helpers ----------------------------------------------------

    @staticmethod
    def _stringer_beam(flight, y, top_z_at_zero, depth, thickness, x_start, x_end, side):
        """A stringer parallel to the pitch with its top edge through (0, top_z_at_zero), extended to cover plumb cuts."""
        a = flight.slope
        d = flight.vector(math.cos(a), 0, math.sin(a))
        n = flight.vector(-math.sin(a), 0, math.cos(a))
        extension = depth * math.tan(a) + 10.0
        x0, x1 = x_start - extension, x_end + extension
        tan_a = math.tan(a)
        zc0 = top_z_at_zero + x0 * tan_a - depth / (2.0 * math.cos(a))
        zc1 = top_z_at_zero + x1 * tan_a - depth / (2.0 * math.cos(a))
        line = Line(flight.point(x0, y, zc0), flight.point(x1, y, zc1))
        beam = Beam.from_centerline(line, width=thickness, height=depth, z_vector=n)
        assert beam.frame.xaxis.dot(d) > 0
        return _tag(beam, StringerSystem.STRINGER, flight=flight.index, side=side)

    @staticmethod
    def _base_level(flight, ctx, y_center):
        """Local z of the plane the stringer foot stands on."""
        landing = flight.landing_before
        if landing is None:
            return 0.0
        point = flight.point(0, y_center, 0)
        local = landing.stair_frame.to_local_coordinates(point)
        return 0.0 if landing.contains_xy(local[0], local[1]) else -ctx.deck_thickness

    @staticmethod
    def _top_connection(flight, ctx, stringer, x_end, result):
        """Butts the stringer into the arrival trimmer of a landing, or cuts it plumb at the floor edge."""
        landing = flight.landing_after
        trimmer = ctx.arrival_trimmers.get(landing.index) if landing is not None else None
        if trimmer is not None:
            result.joints.append(TButtJoint(stringer, trimmer))
        else:
            result.deferred_features.append((stringer, _plumb_cut(flight, stringer, x_end, keep_positive=False)))

    def _risers(self, flight, ctx, y_start, y_end):
        """Riser beams of a flight. Riser j stands on tread j-1 and reaches into a groove under tread j."""
        risers = []
        if not ctx.risers:
            return risers
        n, r, g = flight.riser_count, flight.riser, flight.going
        for j in range(1, n + 1):
            z_bottom = (j - 1) * r
            z_top = j * r - ctx.tread_thickness + ctx.riser_groove_depth if j < n else j * r - ctx.deck_thickness
            x0 = (j - 1) * g
            risers.append(_cross_beam(flight, x0, x0 + ctx.riser_thickness, z_bottom, z_top, y_start, y_end, self.RISER, step=j))
        return risers

    def _treads(self, flight, ctx, y_start, y_end):
        treads = []
        r, g, t = flight.riser, flight.going, ctx.tread_thickness
        for j in range(1, flight.riser_count):
            x_front = (j - 1) * g - ctx.nosing
            x_back = j * g + ctx.riser_thickness
            treads.append(_cross_beam(flight, x_front, x_back, j * r - t, j * r, y_start, y_end, self.TREAD, step=j))
        return treads

    @staticmethod
    def _riser_grooves(flight, ctx, treads, y_start, y_end, result):
        """Free Pocket grooves under each tread that take the top of the riser below it."""
        if not ctx.risers or ctx.riser_groove_depth <= 0:
            return
        r, g, t, gd = flight.riser, flight.going, ctx.tread_thickness, ctx.riser_groove_depth
        for tread in treads:
            j = tread.attributes["step"]
            x0 = (j - 1) * g
            length = abs(y_end - y_start)
            center = flight.point(x0 + ctx.riser_thickness / 2.0, 0.5 * (y_start + y_end), j * r - t + gd / 2.0 - 0.5)
            frame = Frame(center, flight.vector(1, 0, 0), flight.vector(0, 1, 0))
            volume = box_polyhedron(frame, ctx.riser_thickness, length + 2.0, gd + 1.0)

            def _groove(tread=tread, volume=volume):
                return [free(Pocket.from_volume_and_element(volume, tread, ref_side_index=_ref_side_facing(tread, flight.vector(0, 0, -1))))]

            result.deferred_features.append((tread, _groove))


class HousedStringers(StringerSystem):
    """Two closed stringers outside the clear width; treads and risers are housed into their inner faces.

    Treads and risers are joined with :class:`~compas_timber.connections.TButtJoint` using a closed pocket
    (``force_pocket=True``) of *housing_depth*. Risers sit in a free groove under the tread above.

    Parameters
    ----------
    thickness : float
        Stringer thickness.
    depth : float, optional
        Stringer depth perpendicular to the pitch; computed when omitted.
    housing_depth : float
        Depth of the housings for treads and risers.
    margin_above : float
        Distance of the stringer's top edge above the nosing line, perpendicular to the pitch.
    margin_below : float
        Minimum material below the deepest housing.
    end_margin : float
        Stringer length beyond the first nosing.

    """

    def __init__(self, thickness=60.0, depth=None, housing_depth=15.0, margin_above=50.0, margin_below=40.0, end_margin=20.0, name=None):
        super(HousedStringers, self).__init__(thickness=thickness, depth=depth, end_margin=end_margin, name=name)
        self.housing_depth = housing_depth
        self.margin_above = margin_above
        self.margin_below = margin_below

    @property
    def __data__(self):
        data = super(HousedStringers, self).__data__
        data.update({"housing_depth": self.housing_depth, "margin_above": self.margin_above, "margin_below": self.margin_below})
        return data

    @property
    def side_band(self):
        return self.thickness

    def required_depth(self, flight, ctx):
        """Stringer depth needed to contain all housings plus *margin_below*."""
        a = flight.slope
        r, g, t = flight.riser, flight.going, ctx.tread_thickness
        top0 = flight.nosing_z(0.0, ctx.nosing) + self.margin_above / math.cos(a)

        def below_top(x, z):
            return (top0 + x * math.tan(a) - z) * math.cos(a)

        deepest = 0.0
        for j in range(1, flight.riser_count):
            deepest = max(deepest, below_top(j * g + ctx.riser_thickness, j * r - t))
        if ctx.risers:
            for j in range(1, flight.riser_count + 1):
                deepest = max(deepest, below_top((j - 1) * g + ctx.riser_thickness, (j - 1) * r))
        return deepest + self.margin_below

    def build(self, flight, ctx):
        result = PartsResult()
        a = flight.slope
        w, T = flight.width, self.thickness
        required = self.required_depth(flight, ctx)
        depth = self.depth if self.depth is not None else ceil_to(required, 10.0)
        if depth < required - 1e-6:
            result.warnings.append("Flight {}: stringer depth {:.0f} is less than the {:.0f} needed for the housings.".format(flight.index, depth, required))
        top0 = flight.nosing_z(0.0, ctx.nosing) + self.margin_above / math.cos(a)
        x_start = -(ctx.nosing + self.end_margin)
        x_end = flight.run_end

        stringers = []
        for side, y in (("right", -T / 2.0), ("left", w + T / 2.0)):
            stringer = self._stringer_beam(flight, y, top0, depth, T, x_start, x_end, side)
            stringers.append(stringer)
            result.deferred_features.append((stringer, _plumb_cut(flight, stringer, x_start)))
            result.deferred_features.append((stringer, _level_cut(flight, stringer, self._base_level(flight, ctx, y))))
            self._top_connection(flight, ctx, stringer, x_end, result)

        y_start, y_end = -T / 2.0, w + T / 2.0
        treads = self._treads(flight, ctx, y_start, y_end)
        risers = self._risers(flight, ctx, y_start, y_end)
        for part in treads + risers:
            for stringer in stringers:
                result.joints.append(TButtJoint(part, stringer, mill_depth=self.housing_depth, force_pocket=True))
        self._riser_grooves(flight, ctx, treads, -self.housing_depth, w + self.housing_depth, result)

        result.beams.extend(stringers + treads + risers)
        return result


class CutStringers(StringerSystem):
    """Open (cut) stringers under the treads, with a seat notch per step.

    The saw-tooth profile is made of one free :class:`~compas_timber.fabrication.BirdsMouth` per step
    (level seat for the tread, plumb face behind the riser). Treads and risers rest on the stringers and
    span the full clear width.

    Parameters
    ----------
    thickness : float
        Stringer thickness.
    depth : float, optional
        Stringer depth perpendicular to the pitch; computed from *waist* when omitted.
    waist : float
        Minimum material between the notch roots and the bottom edge.
    count : int
        Number of stringers, spread evenly with the outer ones flush to the clear edges.
    inset : float
        Distance of the outer stringers from the clear edges.

    """

    def __init__(self, thickness=60.0, depth=None, waist=120.0, count=2, inset=0.0, name=None):
        super(CutStringers, self).__init__(thickness=thickness, depth=depth, end_margin=0.0, name=name)
        self.waist = waist
        self.count = count
        self.inset = inset

    @property
    def __data__(self):
        return {"thickness": self.thickness, "depth": self.depth, "waist": self.waist, "count": self.count, "inset": self.inset}

    def stringer_positions(self, width):
        """Local y of the stringer centre lines."""
        T = self.thickness
        if self.count == 1:
            return [width / 2.0]
        y0 = self.inset + T / 2.0
        y1 = width - self.inset - T / 2.0
        return [y0 + (y1 - y0) * i / (self.count - 1) for i in range(self.count)]

    def build(self, flight, ctx):
        result = PartsResult()
        a = flight.slope
        n, r, g, t = flight.riser_count, flight.riser, flight.going, ctx.tread_thickness
        tr = ctx.riser_thickness
        notch = r * math.cos(a)
        required = notch + self.waist
        depth = self.depth if self.depth is not None else ceil_to(required, 10.0)
        if depth < notch + 40.0:
            result.warnings.append("Flight {}: stringer depth {:.0f} leaves less than 40 below the seat notches.".format(flight.index, depth))
        # top line through the convex corners (p_j, j*r - t) with p_j = (j - 1) * g + tr
        top0 = (r - t) - tr * math.tan(a)
        x_start = tr
        x_end = flight.run_end

        stringers = []
        for i, y in enumerate(self.stringer_positions(flight.width)):
            side = "center" if self.count == 1 else ("right" if i == 0 else ("left" if i == self.count - 1 else "inner"))
            stringer = self._stringer_beam(flight, y, top0, depth, self.thickness, x_start, x_end, side)
            stringers.append(stringer)
            result.deferred_features.append((stringer, _plumb_cut(flight, stringer, x_start)))
            result.deferred_features.append((stringer, _level_cut(flight, stringer, self._base_level(flight, ctx, y))))
            for k in range(1, n):
                result.deferred_features.append((stringer, self._seat_notch(flight, stringer, k * g + tr, k * r - t)))
            self._top_connection(flight, ctx, stringer, x_end, result)

        treads = self._treads(flight, ctx, 0.0, flight.width)
        risers = self._risers(flight, ctx, 0.0, flight.width)
        self._riser_grooves(flight, ctx, treads, 0.0, flight.width, result)
        result.beams.extend(stringers + treads + risers)
        return result

    @staticmethod
    def _seat_notch(flight, stringer, x_plumb, z_seat):
        seat = Plane(flight.point(x_plumb, 0, z_seat), flight.vector(0, 0, 1))
        plumb = Plane(flight.point(x_plumb, 0, z_seat), flight.vector(-1, 0, 0))
        return lambda: [free(BirdsMouth.from_planes_and_element([seat, plumb], stringer))]


class MonoStringer(CutStringers):
    """A single, wide cut stringer centred under the treads (open risers by default on the stair)."""

    def __init__(self, thickness=140.0, depth=None, waist=160.0, name=None):
        super(MonoStringer, self).__init__(thickness=thickness, depth=depth, waist=waist, count=1, name=name)

    @property
    def __data__(self):
        return {"thickness": self.thickness, "depth": self.depth, "waist": self.waist}
