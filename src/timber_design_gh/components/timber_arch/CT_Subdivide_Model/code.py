# r: timber_design>=0.3.1
"""Subdivides the panels of a joined model and joins the pieces."""

import Grasshopper
import System
from compas.scene import Scene

from timber_design_gh import warning
from timber_design_populator import subdivide_and_join


class SubdivideModel(Grasshopper.Kernel.GH_ScriptInstance):
    @property
    def component(self):
        return ghenv.Component  # type: ignore

    def RunScript(
        self,
        Model,
        SubdivisionRules: System.Collections.Generic.List[object],
        JointRules: System.Collections.Generic.List[object],
        MaxDistance: float,
    ):
        if Model is None:
            return None, None, None, None, None, None
        subdivision_rules = [getattr(r, "Value", r) for r in (SubdivisionRules or []) if r is not None]
        joint_rules = [getattr(r, "Value", r) for r in (JointRules or []) if r is not None]
        if not subdivision_rules:
            self.component.Message = "no rules"
            return Model, [], [], [], None, None
        before = set(str(e.guid) for e in Model.elements())
        # Copies the model, finds its candidates again, divides the panels the rules match (each becomes the group
        # of its pieces, which inherit its candidates), joins what has no joint yet, and processes the joinery.
        model, debug_info, messages = subdivide_and_join(Model, subdivision_rules, joint_rules, max_distance=MaxDistance)
        for message in messages:
            warning(self.component, message)
        if debug_info.has_errors:
            warning(self.component, "Error found during joint creation. See DebugInfo output for details.")

        subdivided = [p for p in model.panels if p.attributes.get("subdivided")]
        pieces = [p for p in model.panels if p.parent in subdivided]
        piece_guids = set(str(p.guid) for p in pieces)
        new_elements = [e for e in model.elements() if str(e.guid) not in before and str(e.guid) not in piece_guids]

        scene = Scene()
        for element in pieces + new_elements:
            scene.add(element.compute_modelgeometry())
        self.component.Message = "{} panels -> {} pieces".format(len(subdivided), len(pieces))
        if new_elements:
            self.component.Message += ", {} new".format(len(new_elements))
        return model, pieces, new_elements, scene.draw(), debug_info, messages
