# r: timber_design>=0.3.1
"""Builds a timber stair as a TimberModel: beams with compas_timber joints and BTLx processings."""

import Grasshopper
import Rhino
from compas.scene import Scene
from compas_rhino.conversions import plane_to_compas_frame
from compas_timber.elements import Beam

from timber_design_gh import error
from timber_design_gh import kwargs_by_input_name
from timber_design_gh import warning
from timber_design_rules import DebugInfomation
from timber_design_stairs import Balustrade
from timber_design_stairs import LandingFrame
from timber_design_stairs import Stair
from timber_design_stairs import StairLayout
from timber_design_stairs import StairRuleError
from timber_design_stairs import StairRules
from timber_design_stairs import StringerSystem

OPTIONS = ["risers", "tread_thickness", "riser_thickness", "nosing", "riser_groove_depth", "riser_count", "going"]
# input name, expected type, component that makes it
SUBSYSTEMS = [
    ("layout", StairLayout, "CT: Stair Layout"),
    ("stringers", StringerSystem, "CT: Housed Stringers, CT: Cut Stringers or CT: Mono Stringer"),
    ("rules", StairRules, "CT: Stair Rules"),
    ("balustrade", Balustrade, "CT: Stair Balustrade"),
    ("landing", LandingFrame, "CT: Stair Landing Frame"),
]


class StairComponent(Grasshopper.Kernel.GH_ScriptInstance):
    @property
    def component(self):
        return ghenv.Component  # type: ignore

    def RunScript(
        self,
        plane: Rhino.Geometry.Plane,
        total_rise: float,
        width: float,
        layout,
        stringers,
        rules,
        balustrade,
        landing,
        risers: bool,
        tread_thickness: float,
        riser_thickness: float,
        nosing: float,
        riser_groove_depth: float,
        riser_count: int,
        going: float,
        strict: bool,
        CreateGeometry: bool,
    ):
        if total_rise is None or width is None:
            warning(self.component, "Input parameters total_rise and width are required.")
            return None, None, None, None, None
        self.check_units()

        subsystems = {}
        for name, value in zip([s[0] for s in SUBSYSTEMS], [layout, stringers, rules, balustrade, landing]):
            subsystems[name] = self.subsystem(name, getattr(value, "Value", value))
            if subsystems[name] is False:
                return None, None, None, None, None

        args = [plane, total_rise, width, layout, stringers, rules, balustrade, landing, risers, tread_thickness, riser_thickness, nosing, riser_groove_depth, riser_count, going]
        options = kwargs_by_input_name(ghenv, args, OPTIONS)
        frame = plane_to_compas_frame(plane) if plane is not None else None

        try:
            stair = Stair(total_rise, width, frame=frame, **dict(subsystems, **options))
            model = stair.build(strict=bool(strict))
        except StairRuleError as e:
            error(self.component, "The stair breaks its rules: {}".format(e))
            return None, None, None, None, None
        except ValueError as e:
            error(self.component, str(e))
            return None, None, None, None, None

        debug_info = DebugInfomation()
        debug_info.add_joint_error(list(stair.debug_info.joint_errors))
        geometry, failures = self.draw(model, CreateGeometry is not False)
        debug_info.add_feature_error(failures)

        for violation in stair.debug_info.violations:
            warning(self.component, "Rule: {}".format(violation.message))
        if stair.debug_info.warnings or stair.debug_info.feature_errors:
            warning(self.component, "Construction warnings, see Info.")
        if debug_info.has_errors:
            warning(self.component, "Joint or feature errors, see DebugInfo.")

        return model, geometry, stair, self.info(stair, model), debug_info

    def subsystem(self, name, value):
        """The value of a sub-system input; False (after an error message) if it is of the wrong type."""
        expected, maker = {s[0]: (s[1], s[2]) for s in SUBSYSTEMS}[name]
        if value is None or isinstance(value, expected):
            return value
        error(self.component, "Input {} takes a {} from {}, got {}.".format(name, expected.__name__, maker, type(value).__name__))
        return False

    def check_units(self):
        units = Rhino.RhinoDoc.ActiveDoc.GetUnitSystemName(True, True, True, True)
        if units != "mm":
            warning(self.component, "Stair dimensions are in mm, but the document's units are {}.".format(units))

    def draw(self, model, create_geometry):
        """Geometry of all beams; a beam whose processings fail is drawn as its blank."""
        scene = Scene()
        failures = []
        for element in model.elements():
            if not create_geometry and isinstance(element, Beam):
                scene.add(element.blank)
                continue
            try:
                scene.add(element.geometry)
            except Exception as e:  # noqa: BLE001 - one failing beam must not hide the stair
                warning(self.component, "{} is shown without its processings: {}".format(element.attributes.get("category"), e))
                scene.add(element.blank)
            if getattr(element, "debug_info", False):
                failures.append(element.debug_info)
        return scene.draw(), failures

    def info(self, stair, model):
        geometry = stair.geometry
        lines = [
            "{} risers of {:.1f}, going {:.1f}, 2R+G = {:.1f}".format(
                geometry.riser_count, geometry.riser, geometry.going, stair.rules.step_length(geometry.riser, geometry.going)
            ),
            "flights: {}".format(", ".join(str(f.riser_count) for f in geometry.flights)),
            "landings: {}".format(len(geometry.landings)),
            "parts: {}".format(", ".join("{} {}".format(len(beams), category) for category, beams in sorted(stair.parts.items()))),
            "joints: {}".format(len(list(model.joints))),
        ]
        lines += ["rule violation: {}".format(v.message) for v in stair.debug_info.violations]
        lines += ["warning: {}".format(w) for w in stair.debug_info.warnings]
        lines += ["joint error: {}".format(e) for e in stair.debug_info.joint_errors]
        lines += ["processing not created on {}: {}".format(beam.attributes.get("category"), e) for beam, e in stair.debug_info.feature_errors]
        return "\n".join(lines)
