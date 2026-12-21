from __future__ import annotations

from archkit.panel_features import BeamConnectionInterface
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Plane
from compas.geometry import Point
from compas.geometry import Polyline
from compas.geometry import Vector
from compas.geometry import dot_vectors
from compas.geometry import intersection_line_plane
from compas_joining.connections import BeamPlateConnectionSolver
from compas_joining.connections import Joint
from compas_joining.connections import JointTopology
from compas_joining.elements import BeamLike
from compas_joining.elements import PlateLike
from compas_timber.errors import BeamJoiningError
from compas_timber.fabrication import JackRafterCutProxy


class BeamPanelJoint(Joint):
    """Base class of the joints between a beam-like element (e.g. a column) and a panel (e.g. a floor slab).

    The joint creates a :class:`~archkit.panel_features.BeamConnectionInterface` on the panel: the
    beam's footprint on the panel face it stands on.  Like a panel joint, it carries a ``detail``
    and never reads it: at the populate stage, once the panel's panel type is known,
    :func:`~timber_design_populator.add_panel_joint_details` turns the detail into a detail set on
    the interface, which the panel's populator builds (e.g. a bearing pocket under the column).

    The topology is the one :class:`~compas_joining.connections.BeamPlateConnectionSolver` finds:
    ``compute_topologies()`` creates the joint candidates of beam/panel pairs with it, and a
    :class:`~timber_design_rules.TopologyRule` for the joint's ``SUPPORTED_TOPOLOGY`` promotes them.

    Parameters
    ----------
    beam : :class:`~compas_timber.elements.Beam`
        The beam-like element.
    panel : :class:`~archkit.elements.Panel`
        The panel.
    topology : int, optional
        Found with :class:`~compas_joining.connections.BeamPlateConnectionSolver` when unset.
    detail : :class:`~timber_design_populator.BeamPanelJointDetail`, optional
        How the connection is built inside the panel.  Without one the interface gets no detail set
        and the panel is populated as if the beam were not there.
    **kwargs
        Passed to :class:`~compas_joining.connections.Joint`, e.g. ``location``.

    Attributes
    ----------
    interface : :class:`~archkit.panel_features.BeamConnectionInterface` or None
        The interface on the panel, once :meth:`add_features` has run.
    """

    MAX_DISTANCE = 1.0  # how far a beam end may lie outside the panel, for finding the topology

    def __init__(self, beam=None, panel=None, topology=None, detail=None, **kwargs):
        if isinstance(beam, PlateLike) and isinstance(panel, BeamLike):
            beam, panel = panel, beam  # a candidate holds the beam first, but be lenient
        super().__init__(elements=(beam, panel), topology=topology, **kwargs)
        self.detail = detail
        self.interface = None
        if self.beam is not None and self.panel is not None and self.topology == JointTopology.TOPO_UNKNOWN:
            self.calculate_topology()

    @property
    def __data__(self):
        data = super().__data__
        data["detail"] = self.detail
        return data

    def __repr__(self):
        return "{}({}, {}, {})".format(type(self).__name__, self.beam, self.panel, JointTopology.get_name(self.topology))

    @property
    def beam(self):
        return self.element_a

    @property
    def panel(self):
        return self.element_b

    @classmethod
    def check_elements_compatibility(cls, elements, raise_error=False):
        """A beam-like element and a plate-like element that can take features (a panel), in either order.

        Either order, because joint rules check the elements of a cluster, which are unordered; the
        joint itself puts the beam first.
        """
        elements = list(elements)
        beams = [e for e in elements if isinstance(e, BeamLike)]
        panels = [e for e in elements if isinstance(e, PlateLike) and not isinstance(e, BeamLike) and hasattr(e, "add_feature")]
        ok = len(elements) == 2 and len(beams) == 1 and len(panels) == 1
        if not ok and raise_error:
            raise BeamJoiningError(elements, cls, debug_info="{} joins a beam to a panel.".format(cls.__name__))
        return ok

    def calculate_topology(self):
        """Sets :attr:`topology` from :class:`~compas_joining.connections.BeamPlateConnectionSolver`."""
        info = BeamPlateConnectionSolver().find_topology(self.beam, self.panel, max_distance=self.MAX_DISTANCE)
        self.topology = info.topology
        self.topology_info = info
        return info

    # ------------------------------------------------------------------
    # geometry
    # ------------------------------------------------------------------

    @property
    def _axis(self):
        """The panel's unit normal, from the face of ``outline_a`` to that of ``outline_b``."""
        plane_a, plane_b = self.panel.planes
        axis = Vector(*plane_a.normal).unitized()
        if dot_vectors(Vector.from_start_end(plane_a.point, plane_b.point), axis) < 0:
            axis = -axis
        return axis

    def _depth(self, point):
        """The depth of *point* through the panel: 0 on ``outline_a``'s face, ``thickness`` on ``outline_b``'s."""
        return dot_vectors(Vector.from_start_end(self.panel.planes[0].point, point), self._axis)

    @property
    def face_index(self):
        """The panel face the beam stands on, from the side of its body: 0 for ``outline_a``'s, 1 for ``outline_b``'s.  ``None``: it passes through."""
        return None

    def _face_plane(self, face_index):
        """The plane of panel face *face_index*, its normal pointing into the panel."""
        plane = self.panel.planes[face_index]
        normal = self._axis if face_index == 0 else -self._axis
        return Plane(plane.point, normal)

    def _crossing(self, plane):
        """Where the beam's centerline meets *plane*."""
        point = intersection_line_plane(self.beam.centerline, plane)
        if point is None:
            raise BeamJoiningError(list(self.elements), self, debug_info="The beam is parallel to the panel.")
        return Point(*point)

    def _footprint(self, plane):
        """The beam's cross-section where its long edges meet *plane*, as a closed polyline."""
        points = []
        for edge in self.beam.ref_edges:
            point = intersection_line_plane(Line(edge.start, edge.end), plane)
            if point is None:
                raise BeamJoiningError(list(self.elements), self, debug_info="The beam is parallel to the panel.")
            points.append(Point(*point))
        return Polyline(points + [points[0]])

    def _default_location(self):
        index = self.face_index
        return self._crossing(self.panel.planes[0 if index is None else index])

    # ------------------------------------------------------------------
    # joinery
    # ------------------------------------------------------------------

    def create_interface(self):
        """The :class:`~archkit.panel_features.BeamConnectionInterface` of the beam on the panel."""
        index = self.face_index
        plane = self.panel.planes[0 if index is None else index]
        to_local = self.panel.modeltransformation.inverse()
        origin = self._crossing(plane).transformed(to_local)
        frame = Frame(origin, Vector(1, 0, 0), Vector(0, 1, 0))  # panel-local: z is the panel normal
        outline = self._footprint(plane).transformed(to_local)
        outline = Polyline([Point(p[0] - origin[0], p[1] - origin[1], p[2] - origin[2]) for p in outline.points])
        return BeamConnectionInterface(frame, outline, face_index=index, beam_guid=str(self.beam.guid))

    def add_features(self):
        self.interface = self.create_interface()
        self.panel.add_feature(self.interface)
        self.features = [self.interface]


class BeamPanelButtJoint(BeamPanelJoint):
    """A beam end butting against a face of a panel (``TOPO_END_FACE``), e.g. a column under or on a floor slab.

    The beam is extended to, or cut back at, the panel face on its own side: a column below a
    slab stops at the slab's underside, a column above stands on its top.  The cut is a
    :class:`~compas_timber.fabrication.JackRafterCut`.  The panel gets the column's footprint on
    that face as a :class:`~archkit.panel_features.BeamConnectionInterface`.
    """

    SUPPORTED_TOPOLOGY = JointTopology.TOPO_END_FACE

    @property
    def _end(self):
        """``"start"`` or ``"end"``: the beam end that meets the panel, the one nearer its mid-depth."""
        centerline = self.beam.centerline
        middle = self.panel.thickness / 2.0
        return "start" if abs(self._depth(centerline.start) - middle) <= abs(self._depth(centerline.end) - middle) else "end"

    @property
    def face_index(self):
        centerline = self.beam.centerline
        other = centerline.end if self._end == "start" else centerline.start
        return 0 if self._depth(other) < self.panel.thickness / 2.0 else 1

    @property
    def cut_plane(self):
        """The panel face on the beam's side, its normal pointing away from the beam."""
        return self._face_plane(self.face_index)

    def add_extensions(self):
        try:
            start, end = self.beam.extension_to_plane(self.cut_plane)
        except Exception as error:
            raise BeamJoiningError(list(self.elements), self, debug_info=str(error))
        self.beam.add_blank_extension(start, end, self.guid)

    def add_features(self):
        cut = JackRafterCutProxy.from_plane_and_beam(self.cut_plane, self.beam)
        self.beam.add_features(cut)
        super().add_features()
        self.features = [cut, self.interface]


class BeamPanelThroughJoint(BeamPanelJoint):
    """A beam passing through a panel (``TOPO_THROUGH_FACE``), e.g. a continuous column through a floor slab.

    The beam is not changed.  The panel gets the column's footprint on the face of ``outline_a`` as
    a :class:`~archkit.panel_features.BeamConnectionInterface` with no ``face_index``, for its detail
    to frame and cut the penetration.
    """

    SUPPORTED_TOPOLOGY = JointTopology.TOPO_THROUGH_FACE
