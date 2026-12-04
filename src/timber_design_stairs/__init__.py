"""Buildable timber stairs as compas_timber beams, joints and BTLx processings."""

from .rules import StairRules
from .rules import RuleViolation

from .layout import solve_steps
from .layout import Flight
from .layout import Landing
from .layout import RailNode
from .layout import StairGeometry
from .layout import StairLayout
from .layout import StraightLayout
from .layout import LLayout
from .layout import ULayout

from .stringers import StringerSystem
from .stringers import HousedStringers
from .stringers import CutStringers
from .stringers import MonoStringer

from .landing import LandingFrame
from .balustrade import Balustrade

from .stair import Stair
from .stair import StairDebugInfo
from .stair import StairRuleError

__author__ = ["Oliver Bucklin"]
__copyright__ = "Gramazio Kohler Research"
__license__ = "MIT License"
__email__ = "obucklin@ethz.ch"
__version__ = "0.3.1"

__all__ = [
    "StairRules",
    "RuleViolation",
    "solve_steps",
    "Flight",
    "Landing",
    "RailNode",
    "StairGeometry",
    "StairLayout",
    "StraightLayout",
    "LLayout",
    "ULayout",
    "StringerSystem",
    "HousedStringers",
    "CutStringers",
    "MonoStringer",
    "LandingFrame",
    "Balustrade",
    "Stair",
    "StairDebugInfo",
    "StairRuleError",
]
