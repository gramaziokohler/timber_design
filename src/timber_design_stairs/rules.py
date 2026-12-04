from __future__ import annotations

from compas.data import Data


class RuleViolation(object):
    """A single failed stair rule.

    Parameters
    ----------
    rule : str
        Name of the rule (usually the :class:`StairRules` attribute that was violated).
    message : str
        Human readable description.
    value : float, optional
        The offending value.
    limit : float, optional
        The limit that was exceeded.
    flight_index : int, optional
        Index of the flight the violation applies to, if any.

    """

    def __init__(self, rule, message, value=None, limit=None, flight_index=None):
        self.rule = rule
        self.message = message
        self.value = value
        self.limit = limit
        self.flight_index = flight_index

    def __repr__(self):
        return "RuleViolation({!r}: {})".format(self.rule, self.message)


class StairRules(Data):
    """Pluggable set of geometric stair rules (all lengths in mm).

    The defaults follow the common European practice found in Eurocode-aligned national stair norms:
    the step length rule ``2R + G`` close to 630 mm, at most 18 risers per flight, handrails at 900-1000 mm.
    Use the presets :meth:`generic`, :meth:`residential` and :meth:`public`, override single values with
    keyword arguments, or subclass and override :meth:`check` to implement another norm.

    Parameters
    ----------
    riser_min, riser_max : float
        Allowed riser height range *R*.
    riser_target : float
        Preferred riser height, used by :func:`~timber_design_stairs.solve_steps` to pick the riser count.
    going_min, going_max : float
        Allowed going (tread run) range *G*.
    step_length_min, step_length_max, step_length_target : float
        Allowed and preferred step length ``2R + G``.
    max_risers_per_flight : int
        Maximum number of risers in a flight between landings.
    min_clear_width : float
        Minimum clear walking width.
    handrail_height_min, handrail_height_max : float
        Allowed handrail height, measured vertically above the nosing line (or landing level).
    max_open_riser_gap : float
        Maximum vertical opening between treads of an open-riser stair.
    min_nosing_open_riser : float
        Minimum tread overlap (nosing) of an open-riser stair.
    landing_min_length : float
        Minimum length of a landing in walking direction.

    """

    def __init__(
        self,
        riser_min=140.0,
        riser_max=200.0,
        riser_target=175.0,
        going_min=230.0,
        going_max=330.0,
        step_length_min=590.0,
        step_length_max=650.0,
        step_length_target=630.0,
        max_risers_per_flight=18,
        min_clear_width=800.0,
        handrail_height_min=900.0,
        handrail_height_max=1000.0,
        max_open_riser_gap=120.0,
        min_nosing_open_riser=30.0,
        landing_min_length=800.0,
        name=None,
    ):
        super(StairRules, self).__init__(name=name)
        self.riser_min = riser_min
        self.riser_max = riser_max
        self.riser_target = riser_target
        self.going_min = going_min
        self.going_max = going_max
        self.step_length_min = step_length_min
        self.step_length_max = step_length_max
        self.step_length_target = step_length_target
        self.max_risers_per_flight = max_risers_per_flight
        self.min_clear_width = min_clear_width
        self.handrail_height_min = handrail_height_min
        self.handrail_height_max = handrail_height_max
        self.max_open_riser_gap = max_open_riser_gap
        self.min_nosing_open_riser = min_nosing_open_riser
        self.landing_min_length = landing_min_length

    @property
    def __data__(self):
        return {
            "riser_min": self.riser_min,
            "riser_max": self.riser_max,
            "riser_target": self.riser_target,
            "going_min": self.going_min,
            "going_max": self.going_max,
            "step_length_min": self.step_length_min,
            "step_length_max": self.step_length_max,
            "step_length_target": self.step_length_target,
            "max_risers_per_flight": self.max_risers_per_flight,
            "min_clear_width": self.min_clear_width,
            "handrail_height_min": self.handrail_height_min,
            "handrail_height_max": self.handrail_height_max,
            "max_open_riser_gap": self.max_open_riser_gap,
            "min_nosing_open_riser": self.min_nosing_open_riser,
            "landing_min_length": self.landing_min_length,
            "name": self.name,
        }

    # ------------------------------------------------------------------
    # presets
    # ------------------------------------------------------------------

    @classmethod
    def generic(cls, **kwargs):
        """Generic Eurocode-style rules: riser 140-200, going 230-330, 2R+G 590-650."""
        return cls(**kwargs)

    @classmethod
    def residential(cls, **kwargs):
        """Rules typical for stairs inside a single dwelling."""
        params = dict(riser_max=200.0, riser_target=180.0, going_min=230.0, min_clear_width=800.0, name="residential")
        params.update(kwargs)
        return cls(**params)

    @classmethod
    def public(cls, **kwargs):
        """Rules typical for public and multi-occupancy buildings."""
        params = dict(riser_max=180.0, riser_target=165.0, going_min=260.0, min_clear_width=1000.0, name="public")
        params.update(kwargs)
        return cls(**params)

    # ------------------------------------------------------------------
    # checks
    # ------------------------------------------------------------------

    @property
    def handrail_height_default(self):
        """Middle of the allowed handrail height range."""
        return 0.5 * (self.handrail_height_min + self.handrail_height_max)

    def step_length(self, riser, going):
        """The step length ``2R + G``."""
        return 2.0 * riser + going

    def check(self, stair, geometry=None):
        """Checks a stair against the rules.

        Parameters
        ----------
        stair : :class:`~timber_design_stairs.Stair`
            The stair to check.
        geometry : :class:`~timber_design_stairs.StairGeometry`, optional
            The solved geometry of the stair. Solved from *stair* if omitted.

        Returns
        -------
        list of :class:`RuleViolation`
            Empty when the stair complies. This method never raises.

        """
        geometry = geometry or stair.solve()
        violations = []
        r, g = geometry.riser, geometry.going

        def _range(rule, value, low, high, label, flight_index=None):
            if value < low - 1e-6:
                violations.append(RuleViolation(rule, "{} {:.1f} is below {:.1f}".format(label, value, low), value, low, flight_index))
            elif value > high + 1e-6:
                violations.append(RuleViolation(rule, "{} {:.1f} is above {:.1f}".format(label, value, high), value, high, flight_index))

        _range("riser", r, self.riser_min, self.riser_max, "Riser height")
        _range("going", g, self.going_min, self.going_max, "Going")
        _range("step_length", self.step_length(r, g), self.step_length_min, self.step_length_max, "Step length 2R+G")

        if stair.width < self.min_clear_width - 1e-6:
            violations.append(RuleViolation("min_clear_width", "Clear width {:.1f} is below {:.1f}".format(stair.width, self.min_clear_width), stair.width, self.min_clear_width))

        for flight in geometry.flights:
            if flight.riser_count > self.max_risers_per_flight:
                violations.append(
                    RuleViolation(
                        "max_risers_per_flight",
                        "Flight {} has {} risers, more than {}".format(flight.index, flight.riser_count, self.max_risers_per_flight),
                        flight.riser_count,
                        self.max_risers_per_flight,
                        flight.index,
                    )
                )

        for landing in geometry.landings:
            if landing.walking_length < self.landing_min_length - 1e-6:
                violations.append(
                    RuleViolation(
                        "landing_min_length",
                        "Landing {} is {:.1f} long, shorter than {:.1f}".format(landing.index, landing.walking_length, self.landing_min_length),
                        landing.walking_length,
                        self.landing_min_length,
                    )
                )

        if not stair.risers:
            gap = r - stair.tread_thickness
            if gap > self.max_open_riser_gap + 1e-6:
                violations.append(RuleViolation("max_open_riser_gap", "Open riser gap {:.1f} exceeds {:.1f}".format(gap, self.max_open_riser_gap), gap, self.max_open_riser_gap))
            if stair.nosing < self.min_nosing_open_riser - 1e-6:
                violations.append(
                    RuleViolation(
                        "min_nosing_open_riser",
                        "Nosing {:.1f} of an open-riser stair is below {:.1f}".format(stair.nosing, self.min_nosing_open_riser),
                        stair.nosing,
                        self.min_nosing_open_riser,
                    )
                )

        if stair.balustrade is not None:
            height = stair.balustrade.resolved_handrail_height(self)
            _range("handrail_height", height, self.handrail_height_min, self.handrail_height_max, "Handrail height")

        return violations
