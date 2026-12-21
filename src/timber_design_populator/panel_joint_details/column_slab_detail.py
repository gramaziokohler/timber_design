from __future__ import annotations

from typing import Optional

from timber_design_populator.beam_panel_joints import BeamPanelButtJoint
from timber_design_populator.beam_panel_joints import BeamPanelJoint
from timber_design_populator.beam_panel_joints import BeamPanelThroughJoint
from timber_design_populator.detail_sets.column_slab_detail_sets import ColumnBearingDetailSet
from timber_design_populator.detail_sets.column_slab_detail_sets import ColumnJoistDetailSet
from timber_design_populator.detail_sets.column_slab_detail_sets import ColumnPenetrationDetailSet

from .panel_joint_detail import PanelJointDetail


class BeamPanelJointDetail(PanelJointDetail):
    """Base class of the details of beam-to-panel joints (:class:`~timber_design_populator.BeamPanelJoint`).

    A beam-to-panel joint has one panel, so the detail returns one detail set, for the panel's
    :class:`~archkit.panel_features.BeamConnectionInterface`, from :meth:`panel_detail_set`.
    Subclasses implement it.
    """

    SUPPORTED_JOINTS = (BeamPanelJoint,)
    ABSTRACT = True  # not offered by CT: Panel Joint Detail

    def detail_sets(self, joint, panel_type_a, panel_type_b):
        raise TypeError("{} details a beam-to-panel joint, which has one panel: use panel_detail_set().".format(type(self).__name__))

    def panel_detail_set(self, joint, panel_type):
        """The panel's side of the detail.

        Parameters
        ----------
        joint : :class:`~timber_design_populator.BeamPanelJoint`
            With its interface created.
        panel_type : :class:`~timber_design_populator.PanelType`
            The type ``joint.panel`` is built as.

        Returns
        -------
        :class:`~timber_design_populator.DetailAgentSet`
            The detail set for ``joint.interface``.
        """
        raise NotImplementedError


class ColumnSlabDetail(BeamPanelJointDetail):
    """A simple detail for timber columns meeting a framed floor slab.

    - **Column on, or under, the slab** (:class:`~timber_design_populator.BeamPanelButtJoint`,
      platform framing): the column stops at the slab face and bears on it; inside the slab a
      bearing pocket of solid blocking, framed by trimmer joists, a header and a sill, carries the
      load through the joist layer (:class:`~timber_design_populator.detail_sets.ColumnBearingDetailSet`).
      A column below and a column above at the same place share one pocket.
    - **Column through the slab** (:class:`~timber_design_populator.BeamPanelThroughJoint`,
      balloon framing): the slab is cut around the column with *clearance*, and its joist layer is
      framed around the cut (:class:`~timber_design_populator.detail_sets.ColumnPenetrationDetailSet`).

    Parameters
    ----------
    bearing_margin : float, optional
        How far the bearing pocket reaches past the column on each side.
    block_width : float, optional
        The width of the bearing blocks.  Unset: the slab's ``standard_beam_width``.
    clearance : float, optional
        The gap around a column through the slab.
    frame_width : float, optional
        The width of the trimmers, headers and sills.  Unset: the slab's ``standard_beam_width``.
    """

    SUPPORTED_JOINTS = (BeamPanelButtJoint, BeamPanelThroughJoint)

    def __init__(self, bearing_margin: float = 20.0, block_width: Optional[float] = None, clearance: float = 10.0, frame_width: Optional[float] = None):
        super().__init__()
        self.bearing_margin = bearing_margin
        self.block_width = block_width
        self.clearance = clearance
        self.frame_width = frame_width

    @property
    def __data__(self):
        return {
            "bearing_margin": self.bearing_margin,
            "block_width": self.block_width,
            "clearance": self.clearance,
            "frame_width": self.frame_width,
        }

    def panel_detail_set(self, joint, panel_type):
        if isinstance(joint, BeamPanelThroughJoint):
            return ColumnPenetrationDetailSet(clearance=self.clearance, frame_width=self.frame_width)
        return ColumnBearingDetailSet(margin=self.bearing_margin, block_width=self.block_width, frame_width=self.frame_width)


class ColumnJoistDetail(BeamPanelJointDetail):
    """Timber columns meeting a joist floor, bearing on built-up joists.

    The alternative to :class:`ColumnSlabDetail`'s bearing pocket:

    - **Column on, or under, the slab** (:class:`~timber_design_populator.BeamPanelButtJoint`):
      the column bears on two or more joists ganged together under it, running the full span in
      place of the regular joists there
      (:class:`~timber_design_populator.detail_sets.ColumnJoistDetailSet`).  The load goes to the
      supports in a built-up beam, with no cross-grain blocking, header or sill.  A column below and
      a column above at the same place share the joists.
    - **Column through the slab** (:class:`~timber_design_populator.BeamPanelThroughJoint`): as
      :class:`ColumnSlabDetail`, the slab is cut around the column with *clearance*, and its joist
      layer is framed around the cut.

    Parameters
    ----------
    margin : float, optional
        How far the bearing joists reach past the column on each side, across the joists.
    joist_width : float, optional
        The width of one bearing joist.  Unset: the slab's ``standard_beam_width``.
    min_count : int, optional
        The fewest bearing joists, however narrow the column.
    clearance : float, optional
        The gap around a column through the slab.
    frame_width : float, optional
        The width of the trimmers, headers and sills around a column through the slab.  Unset: the
        slab's ``standard_beam_width``.
    """

    SUPPORTED_JOINTS = (BeamPanelButtJoint, BeamPanelThroughJoint)

    def __init__(self, margin: float = 0.0, joist_width: Optional[float] = None, min_count: int = 2, clearance: float = 10.0, frame_width: Optional[float] = None):
        super().__init__()
        self.margin = margin
        self.joist_width = joist_width
        self.min_count = int(round(min_count))
        self.clearance = clearance
        self.frame_width = frame_width

    @property
    def __data__(self):
        return {
            "margin": self.margin,
            "joist_width": self.joist_width,
            "min_count": self.min_count,
            "clearance": self.clearance,
            "frame_width": self.frame_width,
        }

    def panel_detail_set(self, joint, panel_type):
        if isinstance(joint, BeamPanelThroughJoint):
            return ColumnPenetrationDetailSet(clearance=self.clearance, frame_width=self.frame_width)
        return ColumnJoistDetailSet(margin=self.margin, joist_width=self.joist_width, min_count=self.min_count)
