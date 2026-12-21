"""Joints of a floor's support beams: a column bearing on a beam, a beam ending at a column, and a slab panel bearing on a beam."""

from __future__ import annotations

from archkit.panel_features import BeamConnectionInterface
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Plane
from compas.geometry import Point
from compas.geometry import Polyline
from compas.geometry import Vector
from compas.geometry import closest_point_on_line
from compas.geometry import dot_vectors
from compas_joining.connections import Joint
from compas_joining.connections import JointTopology
from compas_joining.elements import BeamLike
from compas_timber.elements import Beam
from compas_timber.errors import BeamJoiningError
from compas_timber.fabrication import JackRafterCutProxy

from .beam_panel_joint import BeamPanelJoint


class ColumnBeamBearingJoint(Joint):
    """A column bearing on a beam, or a beam on a column (``TOPO_T``): the column end meets the beam's near face.

    The column's end nearer the beam moves onto the face of the beam on the column's side: a column under the beam is
    cut (or extended) to the beam's underside, one on it to its top.  The column must be a compas_timber
    :class:`~compas_timber.elements.Beam`, which takes the cut; the beam can be any beam-like element, e.g. the
    :class:`~archkit.elements.CompositeBeam` of a floor's support mesh.

    Parameters
    ----------
    column : :class:`~compas_timber.elements.Beam`
    beam : :class:`~compas_joining.elements.BeamLike`
    topology : int, optional
    **kwargs
        Passed to :class:`~compas_joining.connections.Joint`, e.g. ``location``.
    """

    SUPPORTED_TOPOLOGY = JointTopology.TOPO_T

    def __init__(self, column=None, beam=None, topology=None, **kwargs):
        if column is not None and beam is not None and _column_first(beam, column):
            column, beam = beam, column  # rules pass a cluster's elements, which are unordered
        super().__init__(elements=(column, beam), topology=topology if topology is not None else JointTopology.TOPO_T, **kwargs)

    def __repr__(self):
        return "ColumnBeamBearingJoint({}, {})".format(self.column, self.beam)

    @property
    def column(self):
        return self.element_a

    @property
    def beam(self):
        return self.element_b

    @classmethod
    def check_elements_compatibility(cls, elements, raise_error=False):
        """A compas_timber beam (the column) and a beam-like element that is not one (e.g. a CompositeBeam), in either order.

        Not two compas_timber beams, so that a rule for ``TOPO_T`` leaves the T-junctions of timber framing alone.
        """
        elements = list(elements)
        ok = len(elements) == 2 and all(isinstance(e, BeamLike) for e in elements) and sum(1 for e in elements if isinstance(e, Beam)) == 1
        if not ok and raise_error:
            raise BeamJoiningError(elements, cls, debug_info="{} joins a timber beam (the column) to another kind of beam-like element.".format(cls.__name__))
        return ok

    # ------------------------------------------------------------------
    # geometry
    # ------------------------------------------------------------------

    @property
    def _column_end(self):
        """The column end nearer the beam's axis."""
        box = self.beam.blank
        axis = Line(box.frame.point, box.frame.point + box.frame.xaxis)
        centerline = self.column.centerline
        return min((centerline.start, centerline.end), key=lambda p: Point(*p).distance_to_point(Point(*closest_point_on_line(p, axis))))

    @property
    def bearing_plane(self):
        """The beam face on the column's side, its normal pointing into the beam (away from the column)."""
        box = self.beam.blank
        center = Point(*closest_point_on_line(self._column_end, Line(box.frame.point, box.frame.point + box.frame.xaxis)))
        column_axis = Vector.from_start_end(self.column.centerline.start, self.column.centerline.end).unitized()
        side, half = max(((box.frame.yaxis, box.ysize / 2.0), (box.frame.zaxis, box.zsize / 2.0)), key=lambda s: abs(dot_vectors(s[0], column_axis)))
        side = Vector(*side).unitized()
        middle = self.column.centerline.point_at(0.5)
        if dot_vectors(side, Vector.from_start_end(center, middle)) < 0:
            side = -side  # towards the column's body, wherever its end is now
        return Plane(center + side * half, -side)

    def _default_location(self):
        plane = self.bearing_plane
        return Point(*plane.point)

    # ------------------------------------------------------------------
    # joinery
    # ------------------------------------------------------------------

    def add_extensions(self):
        try:
            start, end = self.column.extension_to_plane(self.bearing_plane)
        except Exception as error:
            raise BeamJoiningError(list(self.elements), self, debug_info=str(error))
        self.column.add_blank_extension(start, end, self.guid)

    def add_features(self):
        cut = JackRafterCutProxy.from_plane_and_beam(self.bearing_plane, self.column)
        self.column.add_features(cut)
        self.features = [cut]


class BeamColumnButtJoint(Joint):
    """A beam ending at a column (``TOPO_T``): the beam is the main element, the column the cross element.

    The beam is trimmed (or extended) to the face of the column it ends at; the column runs on unchanged, e.g. up to
    the slab the beam carries, so the column, not the beam, meets the slab.  The beam can be any beam-like element
    that is not a compas_timber beam (e.g. the :class:`~archkit.elements.CompositeBeam` of a floor's support mesh);
    the column must be a compas_timber :class:`~compas_timber.elements.Beam`.  Neither gets a cut: a composite beam's
    blank is trimmed short instead.

    Parameters
    ----------
    beam : :class:`~compas_joining.elements.BeamLike`
        The main element, ending at the column.
    column : :class:`~compas_timber.elements.Beam`
        The cross element.
    topology : int, optional
    **kwargs
        Passed to :class:`~compas_joining.connections.Joint`, e.g. ``location``.
    """

    SUPPORTED_TOPOLOGY = JointTopology.TOPO_T

    def __init__(self, beam=None, column=None, topology=None, **kwargs):
        if beam is not None and column is not None and isinstance(beam, Beam) and not isinstance(column, Beam):
            beam, column = column, beam  # rules pass a cluster's elements, which are unordered
        super().__init__(elements=(beam, column), topology=topology if topology is not None else JointTopology.TOPO_T, **kwargs)

    def __repr__(self):
        return "BeamColumnButtJoint({}, {})".format(self.beam, self.column)

    @property
    def beam(self):
        return self.element_a

    @property
    def column(self):
        return self.element_b

    @classmethod
    def check_elements_compatibility(cls, elements, raise_error=False):
        """A compas_timber beam (the column) and a beam-like element that is not one (the beam), in either order."""
        return ColumnBeamBearingJoint.check_elements_compatibility(elements, raise_error=raise_error)

    @property
    def _beam_end(self):
        """The beam end nearer the column's axis."""
        line = self.column.centerline
        centerline = self.beam.centerline
        return min((centerline.start, centerline.end), key=lambda p: Point(*p).distance_to_point(Point(*closest_point_on_line(p, line))))

    @property
    def cutting_plane(self):
        """The column face the beam ends at, its normal pointing into the column (away from the beam)."""
        box = self.column.blank
        line = Line(box.frame.point, box.frame.point + box.frame.xaxis)
        end = self._beam_end
        center = Point(*closest_point_on_line(end, line))
        beam_axis = Vector.from_start_end(self.beam.centerline.start, self.beam.centerline.end).unitized()
        side, half = max(((box.frame.yaxis, box.ysize / 2.0), (box.frame.zaxis, box.zsize / 2.0)), key=lambda s: abs(dot_vectors(s[0], beam_axis)))
        side = Vector(*side).unitized()
        middle = self.beam.centerline.point_at(0.5)
        if dot_vectors(side, Vector.from_start_end(center, middle)) < 0:
            side = -side  # towards the beam's body
        return Plane(center + side * half, -side)

    def _default_location(self):
        return Point(*self.cutting_plane.point)

    def add_extensions(self):
        try:
            start, end = self.beam.extension_to_plane(self.cutting_plane)
        except Exception as error:
            raise BeamJoiningError(list(self.elements), self, debug_info=str(error))
        self.beam.add_blank_extension(start, end, self.guid)

    def add_features(self):
        self.features = []


def _column_first(a, b):
    """Whether *a*, not *b*, is the column: the compas_timber beam, or (both or neither) the one ending at the other."""
    if isinstance(a, Beam) != isinstance(b, Beam):
        return isinstance(a, Beam)

    def gap(main, cross):
        box = cross.blank
        axis = Line(box.frame.point, box.frame.point + box.frame.xaxis)
        return min(Point(*p).distance_to_point(Point(*closest_point_on_line(p, axis))) for p in (main.centerline.start, main.centerline.end))

    return gap(a, b) < gap(b, a)


class BeamPanelBearingJoint(BeamPanelJoint):
    """A panel bearing on a beam (``TOPO_FACE_FACE``), e.g. a floor panel on a support beam under it.

    Neither element changes.  The panel gets the strip where the beam's face meets it, clipped to the panel, as a
    :class:`~archkit.panel_features.BeamConnectionInterface` on the face the beam touches, for a detail to build on.
    """

    SUPPORTED_TOPOLOGY = JointTopology.TOPO_FACE_FACE

    @property
    def face_index(self):
        box = self.beam.blank
        return 1 if self._depth(box.frame.point) > self.panel.thickness / 2.0 else 0

    def _default_location(self):
        return Point(*self.beam.blank.frame.point)

    def add_features(self):
        """The beam's strip on the panel; none if the beam (after its trims) does not reach the panel."""
        self.interface = self.create_interface()
        if self.interface is None:
            self.features = []
            return
        self.panel.add_feature(self.interface)
        self.features = [self.interface]

    def create_interface(self):
        """The strip, or ``None`` if the beam's face misses the panel."""
        index = self.face_index
        to_local = self.panel.modeltransformation.inverse()
        box = self.beam.blank
        corners = [Point(*p).transformed(to_local) for p in box.points]
        z = 0.0 if index == 0 else self.panel.thickness
        touching = [p for p in corners if abs(p[2] - z) < max(1.0, 1e-6 * self.panel.thickness)]
        if len(touching) != 4:
            raise BeamJoiningError(list(self.elements), self, debug_info="The beam does not lie flush on the panel.")
        strip = _convex_order([(p[0], p[1]) for p in touching])
        outline = [(p[0], p[1]) for p in self.panel.local_outline_a.points[:-1]]
        # the panel clipped by the (convex) strip: a piece of a subdivided panel need not be convex
        clipped = _dedupe(clip_convex(outline, strip))
        if len(clipped) < 3:
            return None  # e.g. a beam trimmed to a column that reached this panel only inside the column
        cx = sum(p[0] for p in clipped) / len(clipped)
        cy = sum(p[1] for p in clipped) / len(clipped)
        frame = Frame(Point(cx, cy, z), Vector(1, 0, 0), Vector(0, 1, 0))
        polyline = Polyline([Point(p[0] - cx, p[1] - cy, 0.0) for p in clipped] + [Point(clipped[0][0] - cx, clipped[0][1] - cy, 0.0)])
        return BeamConnectionInterface(frame, polyline, face_index=index, beam_guid=str(self.beam.guid))


def _dedupe(points, tolerance=1e-6):
    """*points* without consecutive repeats, which clipping a concave polygon can leave."""
    result = []
    for p in points:
        if not result or abs(p[0] - result[-1][0]) > tolerance or abs(p[1] - result[-1][1]) > tolerance:
            result.append(p)
    while len(result) > 1 and abs(result[0][0] - result[-1][0]) <= tolerance and abs(result[0][1] - result[-1][1]) <= tolerance:
        result.pop()
    return result


def _convex_order(points):
    """*points* (2D) in counter-clockwise order around their centroid."""
    import math

    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    return sorted(points, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))


def clip_convex(subject, clip):
    """Sutherland-Hodgman: the part of polygon *subject* inside convex polygon *clip* (2D point lists, any winding).

    *subject* may be concave; *clip* must be convex.
    """

    def area(poly):
        return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly))) / 2.0

    if area(clip) < 0:
        clip = list(reversed(clip))
    output = list(subject)
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]
        if not output:
            break

        def inside(p):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= -1e-9

        def crossing(p, q):
            dx1, dy1 = q[0] - p[0], q[1] - p[1]
            dx2, dy2 = b[0] - a[0], b[1] - a[1]
            denominator = dx1 * dy2 - dy1 * dx2
            t = ((a[0] - p[0]) * dy2 - (a[1] - p[1]) * dx2) / denominator
            return (p[0] + t * dx1, p[1] + t * dy1)

        current, output = output, []
        for j, p in enumerate(current):
            q = current[(j + 1) % len(current)]
            if inside(p):
                output.append(p)
                if not inside(q):
                    output.append(crossing(p, q))
            elif inside(q):
                output.append(crossing(p, q))
    return output
