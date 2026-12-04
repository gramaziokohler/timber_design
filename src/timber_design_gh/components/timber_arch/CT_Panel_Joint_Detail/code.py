# r: timber_design>=0.3.1
# flake8: noqa
import inspect
import Grasshopper

from timber_design_gh import kwargs_by_input_name
from timber_design_gh import manage_cpython_dynamic_params
from timber_design_gh import panel_joint_detail_classes
from timber_design_gh import rename_cpython_gh_output


class PanelJointDetailComponent(Grasshopper.Kernel.GH_ScriptInstance):
    def __init__(self):
        super(PanelJointDetailComponent, self).__init__()
        self.detail_types = panel_joint_detail_classes()
        self.detail_type = self.detail_types.get(ghenv.Component.Params.Output[0].NickName, None)

    def RunScript(self, *args):
        if not self.detail_type:
            ghenv.Component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, "Select a panel joint detail from the context menu (right click)")
            return
        supported = ", ".join(cls.__name__ for cls in self.detail_type.SUPPORTED_JOINTS) or "any panel joint"
        ghenv.Component.Message = "{} ({})".format(self.detail_type.__name__, supported)
        return self.detail_type(**kwargs_by_input_name(ghenv, args, self.arg_names()))

    def arg_names(self):
        return inspect.getfullargspec(self.detail_type.__init__).args[1:]

    def AppendAdditionalMenuItems(self, menu):
        for name in self.detail_types.keys():
            item = menu.Items.Add(name, None, self.on_item_click)
            if self.detail_type and name == self.detail_type.__name__:
                item.Checked = True

    def on_item_click(self, sender, event_info):
        self.detail_type = self.detail_types[str(sender)]
        rename_cpython_gh_output(self.detail_type.__name__, 0, ghenv)
        manage_cpython_dynamic_params(self.arg_names(), ghenv, rename_count=0, permanent_param_count=0)
        ghenv.Component.ExpireSolution(True)
