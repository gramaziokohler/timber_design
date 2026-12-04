"""Private geometry helpers of :mod:`timber_design_stairs`."""

from __future__ import annotations

import math

from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polyhedron
from compas.geometry import Vector


def ceil_to(value, step=10.0):
    """Rounds *value* up to the next multiple of *step*."""
    return math.ceil(value / step - 1e-9) * step


def free(feature):
    """Marks a BTLx processing as a free (non-joinery) feature so that it survives model serialization."""
    feature._is_joinery = False
    return feature


def box_polyhedron(frame, xsize, ysize, zsize):
    """A box centred at *frame* as a 6-faced :class:`~compas.geometry.Polyhedron` (for Pocket volumes)."""
    box = Box(xsize, ysize, zsize, frame=frame)
    vertices, faces = box.to_vertices_and_faces()
    return Polyhedron(vertices, faces)


class LocalFrame(object):
    """Maps local (x, y, z) coordinates of a flight or stair to world coordinates."""

    def __init__(self, frame):
        self.frame = frame
        self.zaxis = frame.xaxis.cross(frame.yaxis).unitized()

    def point(self, x, y, z):
        f = self.frame
        return Point(*(f.point + f.xaxis * x + f.yaxis * y + self.zaxis * z))

    def vector(self, x, y, z):
        f = self.frame
        return Vector(*(f.xaxis * x + f.yaxis * y + self.zaxis * z))

    def line(self, a, b):
        return Line(self.point(*a), self.point(*b))

    def plane_frame(self, point, xaxis, yaxis):
        return Frame(self.point(*point), self.vector(*xaxis), self.vector(*yaxis))


def _box_axes_and_extents(box):
    f = box.frame
    zaxis = f.xaxis.cross(f.yaxis).unitized()
    return Point(*f.point), [f.xaxis.unitized(), f.yaxis.unitized(), zaxis], [box.xsize / 2.0, box.ysize / 2.0, box.zsize / 2.0]


def boxes_overlap(box_a, box_b, tolerance=1e-3):
    """Separating axis test for two oriented boxes.

    Returns True only for a true volumetric overlap; boxes that merely touch (within *tolerance*) do not overlap.

    """
    ca, axes_a, ea = _box_axes_and_extents(box_a)
    cb, axes_b, eb = _box_axes_and_extents(box_b)
    t = Vector.from_start_end(ca, cb)
    candidates = list(axes_a) + list(axes_b)
    for a in axes_a:
        for b in axes_b:
            c = a.cross(b)
            if c.length > 1e-6:
                candidates.append(c.unitized())
    for axis in candidates:
        ra = sum(abs(axis.dot(ax)) * e for ax, e in zip(axes_a, ea))
        rb = sum(abs(axis.dot(ax)) * e for ax, e in zip(axes_b, eb))
        if abs(t.dot(axis)) >= ra + rb - tolerance:
            return False
    return True
