"""The :class:`Stair` orchestrator."""

from __future__ import annotations

from compas.data import Data
from compas.geometry import Frame
from compas_timber.errors import BeamJoiningError
from compas_timber.errors import FeatureApplicationError
from compas_timber.model import TimberModel

from .balustrade import Balustrade
from .landing import LandingFrame
from .layout import LayoutContext
from .layout import StraightLayout
from .layout import solve_steps
from .rules import StairRules
from .stringers import HousedStringers
from .stringers import PartsResult


class BuildContext(object):
    """Dimensions shared by all sub-systems while building a stair."""

    def __init__(self, stair, rules, frame, side_band):
        self.rules = rules
        self.frame = frame
        self.width = stair.width
        self.risers = stair.risers
        self.tread_thickness = stair.tread_thickness
        self.riser_thickness = stair.riser_thickness if stair.risers else 0.0
        self.riser_groove_depth = stair.riser_groove_depth if stair.risers else 0.0
        self.nosing = stair.nosing
        landing = stair.landing or LandingFrame()
        self.deck_thickness = landing.deck_thickness if landing.deck_thickness is not None else stair.tread_thickness
        self.side_band = side_band
        self.arrival_trimmers = {}


class StairDebugInfo(object):
    """Problems found while building a stair.

    Attributes
    ----------
    violations : list of :class:`~timber_design_stairs.RuleViolation`
    warnings : list of str
        Construction problems of the generated parts.
    joint_errors : list of :class:`~compas_timber.errors.BeamJoiningError`
    feature_errors : list of tuple(Beam, Exception)
        Free features that could not be created.

    """

    def __init__(self):
        self.violations = []
        self.warnings = []
        self.joint_errors = []
        self.feature_errors = []

    @property
    def has_errors(self):
        return bool(self.joint_errors or self.feature_errors)

    def __repr__(self):
        return "StairDebugInfo(violations={}, warnings={}, joint_errors={}, feature_errors={})".format(
            len(self.violations), len(self.warnings), len(self.joint_errors), len(self.feature_errors)
        )


class StairRuleError(ValueError):
    """Raised by :meth:`Stair.build` with ``strict=True`` when the stair violates its rules."""

    def __init__(self, violations):
        super(StairRuleError, self).__init__("; ".join(v.message for v in violations))
        self.violations = violations


class Stair(Data):
    """A buildable timber stair between two levels.

    All parts are :class:`~compas_timber.elements.Beam` objects tagged with ``attributes["category"]``
    ('stringer', 'tread', 'riser', 'newel', 'handrail', 'landing_trimmer', 'landing_joist', 'landing_board'),
    connected with compas_timber joints and machined with BTLx processings.

    Parameters
    ----------
    total_rise : float
        Floor to floor height (mm).
    width : float
        Clear walking width between the stringers (housed) or of the treads (cut / mono stringers).
    frame : :class:`~compas.geometry.Frame`, optional
        Stair frame: origin at the bottom floor, at the first riser's front face, on the right clear edge;
        x in walking direction, y to the left. Defaults to the world XY frame.
    layout : :class:`~timber_design_stairs.StairLayout`, optional
        Plan layout. Defaults to :class:`~timber_design_stairs.StraightLayout`.
    stringers : :class:`~timber_design_stairs.StringerSystem`, optional
        Defaults to :class:`~timber_design_stairs.HousedStringers`.
    rules : :class:`~timber_design_stairs.StairRules`, optional
        Defaults to :meth:`StairRules.generic`.
    risers : bool
        Closed (True) or open (False) risers.
    tread_thickness, riser_thickness, nosing : float
    riser_groove_depth : float
        Depth of the groove under each tread that takes the riser below.
    riser_count, going : optional
        Force the step solution (see :func:`~timber_design_stairs.solve_steps`).
    balustrade : :class:`~timber_design_stairs.Balustrade`, optional
        Newels and handrails. None for no balustrade.
    landing : :class:`~timber_design_stairs.LandingFrame`, optional
        Landing framing parameters.

    """

    def __init__(
        self,
        total_rise,
        width,
        frame=None,
        layout=None,
        stringers=None,
        rules=None,
        risers=True,
        tread_thickness=40.0,
        riser_thickness=20.0,
        nosing=30.0,
        riser_groove_depth=10.0,
        riser_count=None,
        going=None,
        balustrade=None,
        landing=None,
        name=None,
    ):
        super(Stair, self).__init__(name=name)
        self.total_rise = total_rise
        self.width = width
        self.frame = frame or Frame.worldXY()
        self.layout = layout or StraightLayout()
        self.stringers = stringers or HousedStringers()
        self.rules = rules or StairRules.generic()
        self.risers = risers
        self.tread_thickness = tread_thickness
        self.riser_thickness = riser_thickness
        self.nosing = nosing
        self.riser_groove_depth = riser_groove_depth
        self.riser_count = riser_count
        self.going = going
        self.balustrade = balustrade
        self.landing = landing
        self.debug_info = StairDebugInfo()
        self.parts = {}

    @property
    def __data__(self):
        return {
            "total_rise": self.total_rise,
            "width": self.width,
            "frame": self.frame,
            "layout": self.layout,
            "stringers": self.stringers,
            "rules": self.rules,
            "risers": self.risers,
            "tread_thickness": self.tread_thickness,
            "riser_thickness": self.riser_thickness,
            "nosing": self.nosing,
            "riser_groove_depth": self.riser_groove_depth,
            "riser_count": self.riser_count,
            "going": self.going,
            "balustrade": self.balustrade,
            "landing": self.landing,
            "name": self.name,
        }

    # ------------------------------------------------------------------
    # geometry
    # ------------------------------------------------------------------

    def _layout_context(self):
        n, r, g = solve_steps(self.total_rise, self.rules, self.riser_count, self.going)
        band = self.stringers.side_band
        if self.balustrade is not None:
            offset, size = self.balustrade.newel_offset(band), self.balustrade.newel_size
        else:
            offset, size = band, 0.0
        landing = self.landing or LandingFrame()
        deck = landing.deck_thickness if landing.deck_thickness is not None else self.tread_thickness
        return LayoutContext(
            self.frame,
            n,
            r,
            g,
            self.width,
            self.riser_thickness if self.risers else 0.0,
            band,
            offset,
            size,
            self.nosing,
            self.stringers.end_margin,
            deck,
        )

    def solve(self):
        """Solves riser count, riser and going and lays out flights and landings.

        Returns
        -------
        :class:`~timber_design_stairs.StairGeometry`

        """
        return self.layout.compute(self._layout_context())

    def check(self):
        """Checks the stair against its rules. Returns a list of :class:`~timber_design_stairs.RuleViolation`."""
        return self.rules.check(self, self.solve())

    # ------------------------------------------------------------------
    # building
    # ------------------------------------------------------------------

    def build(self, model=None, strict=False):
        """Creates all parts, joints and processings in a :class:`~compas_timber.model.TimberModel`.

        Parameters
        ----------
        model : :class:`~compas_timber.model.TimberModel`, optional
            Model to add the stair to. A new one is created when omitted.
        strict : bool
            Raise :class:`StairRuleError` when the stair violates its rules instead of only recording them.

        Returns
        -------
        :class:`~compas_timber.model.TimberModel`

        Notes
        -----
        Problems are collected in :attr:`debug_info`; the created beams by category in :attr:`parts`.

        """
        self.debug_info = StairDebugInfo()
        geometry = self.solve()
        violations = self.rules.check(self, geometry)
        self.debug_info.violations = violations
        if strict and violations:
            raise StairRuleError(violations)

        model = model if model is not None else TimberModel()
        ctx = BuildContext(self, self.rules, self.frame, self.stringers.side_band)
        landing_frame = self.landing or LandingFrame()

        parts = PartsResult()
        notch_candidates = []
        for landing in geometry.landings:
            landing_parts, trimmers = landing_frame.build(landing, ctx)
            ctx.arrival_trimmers[landing.index] = trimmers[landing.arrival_edge]
            parts.extend(landing_parts)
            notch_candidates.extend(trimmers.values())

        for flight in geometry.flights:
            flight_parts = self.stringers.build(flight, ctx)
            parts.extend(flight_parts)
            notch_candidates.extend(b for b in flight_parts.beams if b.attributes.get("category") == "stringer")

        if self.balustrade is not None:
            parts.extend(self.balustrade.build(geometry, ctx, notch_candidates))

        for beam in parts.beams:
            model.add_element(beam)
        for joint in parts.joints:
            model.add_joint(joint)

        self.debug_info.warnings.extend(parts.warnings)
        self.debug_info.joint_errors.extend(model.process_joinery())

        if self.balustrade is not None:
            newels = [b for b in parts.beams if b.attributes.get("category") == Balustrade.NEWEL]
            notches = self.balustrade.notch_joints(newels, notch_candidates)
            for joint in notches:
                model.add_joint(joint)
            parts.joints.extend(notches)
            self.debug_info.joint_errors.extend(model.process_joinery(joints_to_process=notches))

        for beam, factory in parts.deferred_features:
            try:
                beam.add_features(factory())
            except (ValueError, ZeroDivisionError, FeatureApplicationError, BeamJoiningError) as error:
                self.debug_info.feature_errors.append((beam, error))

        self.parts = {}
        for beam in parts.beams:
            self.parts.setdefault(beam.attributes.get("category"), []).append(beam)
        self.geometry = geometry
        return model
