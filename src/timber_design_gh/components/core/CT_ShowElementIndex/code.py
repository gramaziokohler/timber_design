# flake8: noqa
import Grasshopper
import System

from compas_rhino.conversions import point_to_rhino
from compas_timber.elements import Beam
from compas_timber.elements import Plate
from timber_design_gh import list_input_valid_cpython


class ShowElementIndex(Grasshopper.Kernel.GH_ScriptInstance):
    def RunScript(self, model):
        self.pt = []
        self.txt = []

        if not list_input_valid_cpython(ghenv, model, "Model"):
            return
        for element in model.find_all_elements_of_type(Beam) + model.find_all_elements_of_type(Plate):
            self.pt.append(point_to_rhino(element.midpoint))
            self.txt.append(str(element.key))

    def DrawViewportWires(self, arg):
        if ghenv.Component.Locked:
            return
        col = System.Drawing.Color.FromArgb(255, 255, 255, 255)
        # https://developer.rhino3d.com/api/RhinoCommon/html/M_Rhino_Display_DisplayPipeline_Draw2dText_5.htm
        for p, t in zip(self.pt, self.txt):
            arg.Display.Draw2dText(t, col, p, True, 16, "Verdana")
