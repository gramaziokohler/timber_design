try:
    import Grasshopper  # type: ignore
    import Rhino  # type: ignore
    import RhinoCodePluginGH.Parameters  # type: ignore
except (ImportError, SyntaxError):
    pass


def warning(component, message):
    """Add a warning message to the component.

    Parameters
    ----------
    component : Grasshopper.Kernel.IGH_Component
        The component instance. Pre-Rhino8 use `self`. Post-Rhino8 use `ghenv.Component`.
    message : str
        The message to display.
    """
    component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, message)


def error(component, message):
    """Add an error message to the component.

    Parameters
    ----------
    component : Grasshopper.Kernel.IGH_Component
        The component instance. Pre-Rhino8 use `self`. Post-Rhino8 use `ghenv.Component`.
    message : str
        The message to display.
    """
    component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Error, message)


def remark(component, message):
    """Add a remark message to the component.

    Parameters
    ----------
    component : Grasshopper.Kernel.IGH_Component
        The component instance. Pre-Rhino8 use `self`. Post-Rhino8 use `ghenv.Component`.
    message : str
        The message to display.
    """
    component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Remark, message)


def message(component, message):
    """Add a text that will appear under the component.

    Parameters
    ----------
    component : Grasshopper.Kernel.IGH_Component
        The component instance. Pre-Rhino8 use `self`. Post-Rhino8 use `ghenv.Component`.
    message : str
        The message to display.
    """
    component.Message = message


def list_input_valid(component, Param, name):
    if not Param:
        component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, "Input parameter %s failed to collect data" % name)
    else:
        if all([_ is None for _ in Param]):
            component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, "Input parameter %s failed to collect data" % name)
        elif any([_ is None for _ in Param]):
            component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Remark, "Input parameter %s contains some Null values" % name)
            return True
        else:
            return True
    return False


def item_input_valid(component, Param, name):
    if not Param:
        component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, "Input parameter %s failed to collect data" % name)
    else:
        return True
    return False


def get_leaf_subclasses(cls):
    subclasses = []
    for subclass in cls.__subclasses__():
        if not get_leaf_subclasses(subclass):
            subclasses.append(subclass)
        subclasses.extend(get_leaf_subclasses(subclass))
    return subclasses


def get_createable_joints():
    """Returns the list of creatable joint types.

    TODO: this is currently hardcoded but can be done duynamically, however, a better distinction should be made first between abstract and concrete joints.
    TOOD: a typical way of doing that would be to declare the non-creatable base classes abstract and filter those.
    """
    from compas_timber.connections import BallNodeJoint
    from compas_timber.connections import LButtJoint
    from compas_timber.connections import LFrenchRidgeLapJoint
    from compas_timber.connections import LLapJoint
    from compas_timber.connections import LMiterJoint
    from compas_timber.connections import LTenonMortiseJoint
    from compas_timber.connections import TBirdsmouthJoint
    from compas_timber.connections import TButtJoint
    from compas_timber.connections import TDovetailJoint
    from compas_timber.connections import TLapJoint
    from compas_timber.connections import TOliGinaJoint
    from compas_timber.connections import TStepJoint
    from compas_timber.connections import TTenonMortiseJoint
    from compas_timber.connections import XLapJoint
    from compas_timber.connections import XNotchJoint
    from compas_timber.connections import YButtJoint

    return [
        TButtJoint,
        LButtJoint,
        TButtJoint,
        TStepJoint,
        TBirdsmouthJoint,
        LMiterJoint,
        XLapJoint,
        XNotchJoint,
        TLapJoint,
        LLapJoint,
        LFrenchRidgeLapJoint,
        TDovetailJoint,
        BallNodeJoint,
        LTenonMortiseJoint,
        TTenonMortiseJoint,
        YButtJoint,
        TOliGinaJoint,
    ]


def add_gh_param(
    name, io, ghenv, index=None
):  # we could also make beam_names a dict with more info e.g. NickName, Description, Access, hints, etc. this would be defined in joint_options components
    """Adds a parameter to the Grasshopper component.

    Parameters
    ----------
    name : str
        The name of the parameter.
    io : str
        The direction of the parameter. Either "Input" or "Output".
    ghenv : object
        The Grasshopper environment object.

    Returns
    -------
    None

    """
    assert io in ("Output", "Input")
    params = [param.NickName for param in getattr(ghenv.Component.Params, io)]
    if name not in params:
        param = Grasshopper.Kernel.Parameters.Param_GenericObject()
        param.NickName = name
        param.Name = name
        param.Description = name
        param.Access = Grasshopper.Kernel.GH_ParamAccess.item
        param.Optional = True
        if index is None:
            index = getattr(ghenv.Component.Params, io).Count

        registers = dict(Input="RegisterInputParam", Output="RegisterOutputParam")
        getattr(ghenv.Component.Params, registers[io])(param, index)
        ghenv.Component.Params.OnParametersChanged()


def clear_gh_params(ghenv, permanent_param_count=1):
    """Clears all input parameters from the component.

    Parameters
    ----------
    ghenv : object
        The Grasshopper environment object.
    permanent_param_count : int, optional
        The number of parameters that should not be deleted. Default is 1.

    Returns
    -------
    None

    """
    changed = False
    while len(ghenv.Component.Params.Input) > permanent_param_count:
        ghenv.Component.Params.UnregisterInputParameter(ghenv.Component.Params.Input[len(ghenv.Component.Params.Input) - 1], True)
        changed = True
    ghenv.Component.Params.OnParametersChanged()
    return changed


def rename_gh_input(input_name, index, ghenv):
    """Renames a parameter in the Grasshopper component.

    Parameters
    ----------
    ghenv : object
        The Grasshopper environment object.
    input_name : str
        The new name of the parameter.
    index : int
        The index of the parameter to rename.

    Returns
    -------
    None

    """
    param = ghenv.Component.Params.Input[index]
    param.NickName = input_name
    param.Name = input_name
    param.Description = input_name
    ghenv.Component.Params.OnParametersChanged()


def rename_gh_output(output_name, index, ghenv):
    """Renames a parameter in the Grasshopper component.

    Parameters
    ----------
    output_name : str
        The new name of the parameter.
    index : int
        The index of the parameter to rename.
    ghenv : object
        The Grasshopper environment object.

    Returns
    -------
    None

    """
    param = ghenv.Component.Params.Output[index]
    param.NickName = output_name
    param.Name = output_name
    param.Description = output_name
    ghenv.Component.Params.OnParametersChanged()


def manage_dynamic_params(input_names, ghenv, rename_count=0, permanent_param_count=0, keep_connections=True):
    """Clears all input parameters from the component.

    Parameters
    ----------
    input_names : list(str)
        The names of the input parameters.
    ghenv : object
        The Grasshopper environment object.
    rename_count : int, optional
        The number of parameters that should be renamed. Default is 0.
    permanent_param_count : int, optional
        The number of parameters that should not be deleted. Default is 0.

    Returns
    -------
    None

    """
    if not input_names:  # if no names are input
        clear_gh_params(ghenv, permanent_param_count)
        return
    else:
        if keep_connections:
            to_remove = []
            for param in ghenv.Component.Params.Input[permanent_param_count + rename_count :]:
                if param.Name not in input_names:
                    to_remove.append(param)
            for param in to_remove:
                param.IsolateObject()
                ghenv.Component.Params.UnregisterInputParameter(param, True)
            for i, name in enumerate(input_names):
                if i < rename_count:
                    rename_gh_input(name, i + permanent_param_count, ghenv)
                elif name not in [param.Name for param in ghenv.Component.Params.Input]:
                    add_gh_param(name, "Input", ghenv, index=i + permanent_param_count)

        else:
            register_params = False
            if len(ghenv.Component.Params.Input) == len(input_names) + permanent_param_count:  # if param count matches beam_names count
                for i, name in enumerate(input_names):
                    if ghenv.Component.Params.Input[i + permanent_param_count].Name != name:  # if param names don't match
                        register_params = True
                        break
            else:
                register_params = True
            if register_params:
                clear_gh_params(ghenv, permanent_param_count + rename_count)  # we could consider renaming params if we don't want to disconnect GH component inputs
                for i, name in enumerate(input_names):
                    if i < permanent_param_count:
                        continue
                    elif i < rename_count:
                        rename_gh_input(name, i, ghenv)
                    else:
                        add_gh_param(name, "Input", ghenv)


def list_input_valid_cpython(ghenv, Param, name):
    if not Param:
        ghenv.Component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, "Input parameter %s failed to collect data" % name)
    else:
        if all([_ is None for _ in Param]):
            ghenv.Component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, "Input parameter %s failed to collect data" % name)
        elif any([_ is None for _ in Param]):
            ghenv.Component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Remark, "Input parameter %s contains some Null values" % name)
            return True
        else:
            return True
    return False


def item_input_valid_cpython(ghenv, Param, name):
    if not Param and Param != 0:
        ghenv.Component.AddRuntimeMessage(Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning, "Input parameter %s failed to collect data" % name)
    else:
        return True
    return False


def add_cpython_gh_param(
    name, io, ghenv, index=None
):  # we could also make beam_names a dict with more info e.g. NickName, Description, Access, hints, etc. this would be defined in joint_options components
    """Adds a parameter to the Grasshopper component.

    Parameters
    ----------
    name : str
        The name of the parameter.
    io : str
        The direction of the parameter. Either "Input" or "Output".
    ghenv : object
        The Grasshopper environment object.

    Returns
    -------
    None

    """
    assert io in ("Output", "Input")
    existing_param_names = []
    for i in range(len(ghenv.Component.Params.Input)):
        existing_param_names.append(ghenv.Component.Params.Input[i].Name)
    if name not in existing_param_names:
        param = RhinoCodePluginGH.Parameters.ScriptVariableParam()
        param.NickName = name
        param.Name = name
        param.Description = name
        param.Access = Grasshopper.Kernel.GH_ParamAccess.item
        param.Optional = True
        if io == "Input":
            if index is None:
                index = ghenv.Component.Params.Input.Count
            ghenv.Component.Params.RegisterInputParam(param, index)
        else:
            if index is None:
                index = ghenv.Component.Params.Output.Count
            ghenv.Component.Params.RegisterOutputParam(param, index)
        ghenv.Component.VariableParameterMaintenance()
        ghenv.Component.Params.OnParametersChanged()


def clear_cpython_gh_params(ghenv, permanent_param_count=1):
    """Clears all input parameters from the component.

    Parameters
    ----------
    ghenv : object
        The Grasshopper environment object.
    permanent_param_count : int, optional
        The number of parameters that should not be deleted. Default is 1.

    Returns
    -------
    None

    """
    changed = False
    while len(ghenv.Component.Params.Input) > permanent_param_count:
        ghenv.Component.Params.UnregisterInputParameter(ghenv.Component.Params.Input[len(ghenv.Component.Params.Input) - 1], True)
        changed = True
    ghenv.Component.VariableParameterMaintenance()
    ghenv.Component.Params.OnParametersChanged()
    return changed


def rename_cpython_gh_input(input_name, index, ghenv):
    """Renames a parameter in the Grasshopper component.

    Parameters
    ----------
    ghenv : object
        The Grasshopper environment object.
    input_name : str
        The new name of the parameter.
    index : int
        The index of the parameter to rename.

    Returns
    -------
    None

    """
    param = ghenv.Component.Params.Input[index]
    param.NickName = input_name
    param.Name = input_name
    param.Description = input_name
    ghenv.Component.VariableParameterMaintenance()
    ghenv.Component.Params.OnParametersChanged()


def rename_cpython_gh_output(output_name, index, ghenv):
    """Renames a parameter in the Grasshopper component.

    Parameters
    ----------
    output_name : str
        The new name of the parameter.
    index : int
        The index of the parameter to rename.
    ghenv : object
        The Grasshopper environment object.

    Returns
    -------
    None

    """
    param = ghenv.Component.Params.Output[index]
    param.NickName = output_name
    param.Name = output_name
    param.Description = output_name
    ghenv.Component.VariableParameterMaintenance()
    ghenv.Component.Params.OnParametersChanged()


def manage_cpython_dynamic_params(input_names, ghenv, rename_count=0, permanent_param_count=0, keep_connections=True):
    """Clears all input parameters from the component.

    Parameters
    ----------
    input_names : list(str)
        The names of the input parameters.
    ghenv : object
        The Grasshopper environment object.
    rename_count : int, optional
        The number of parameters that should be renamed. Default is 0.
    permanent_param_count : int, optional
        The number of parameters that should not be deleted. Default is 0.

    Returns
    -------
    None

    """
    if not input_names:  # if no names are input
        clear_cpython_gh_params(ghenv, permanent_param_count)
        return
    else:
        if keep_connections:
            to_remove = []
            for i in range((permanent_param_count + rename_count), len(ghenv.Component.Params.Input)):
                if ghenv.Component.Params.Input[i].Name not in input_names:
                    to_remove.append(ghenv.Component.Params.Input[i])
            for param in to_remove:
                ghenv.Component.Params.UnregisterInputParameter(param, True)

            for i, name in enumerate(input_names):
                if i < rename_count:
                    rename_cpython_gh_input(name, i + permanent_param_count, ghenv)
                else:
                    add_cpython_gh_param(name, "Input", ghenv, index=i + permanent_param_count)

        else:
            register_params = False
            if len(ghenv.Component.Params.Input) == len(input_names) + permanent_param_count:  # if param count matches beam_names count
                for i, name in enumerate(input_names):
                    if ghenv.Component.Params.Input[i + permanent_param_count].Name != name:  # if param names don't match
                        register_params = True
                        break
            else:
                register_params = True
            if register_params:
                clear_cpython_gh_params(ghenv, permanent_param_count + rename_count)  # we could consider renaming params if we don't want to disconnect GH component inputs
                for i, name in enumerate(input_names):
                    if i < permanent_param_count:
                        continue
                    elif i < rename_count:
                        rename_cpython_gh_input(name, i, ghenv)
                    else:
                        add_cpython_gh_param(name, "Input", ghenv, index=i + permanent_param_count)
    ghenv.Component.VariableParameterMaintenance()


def manage_cpython_dynamic_output_params(output_names, ghenv, permanent_param_count=0):
    """Synchronizes output parameters to match the given names.

    Removes outputs not in output_names, adds missing ones, preserves existing connections.

    Parameters
    ----------
    output_names : list(str)
        The names of the output parameters.
    ghenv : object
        The Grasshopper environment object.
    permanent_param_count : int, optional
        The number of leading output parameters that should not be modified. Default is 0.

    """
    to_remove = []
    for i in range(permanent_param_count, len(ghenv.Component.Params.Output)):
        if ghenv.Component.Params.Output[i].Name not in output_names:
            to_remove.append(ghenv.Component.Params.Output[i])

    for param in to_remove:
        param.IsolateObject()
        ghenv.Component.Params.UnregisterOutputParameter(param, True)

    for i, name in enumerate(output_names):
        if name not in [ghenv.Component.Params.Output[j].Name for j in range(len(ghenv.Component.Params.Output))]:
            add_cpython_gh_param(name, "Output", ghenv, index=i + permanent_param_count)

    ghenv.Component.VariableParameterMaintenance()
    ghenv.Component.ExpireSolution(True)


def get_guid_and_geometry(obj):
    """
    Try to get the GUID of a referenced Rhino object, otherwise just return the geometry.
    Simpler logic: treat input as possible GUID, try FindId, else return geometry as is.
    """
    guid = None
    geometry = obj
    rhino_obj = Rhino.RhinoDoc.ActiveDoc.Objects.FindId(obj)
    if rhino_obj:
        guid = obj
        geometry = rhino_obj.Geometry
    return guid, geometry


def component_library(ghenv, library=None):
    """*library*, or else the library of the component's document: its project folder (if saved), the user folder and the built-in entries.

    Parameters
    ----------
    ghenv : object
        The component's ``ghenv``.
    library : :class:`~timber_design_populator.Library`, optional

    Returns
    -------
    :class:`~timber_design_populator.Library`
    """
    from timber_design_populator import Library

    library = getattr(library, "Value", library)
    if library is not None:
        return library
    path = document_path(ghenv)
    return Library.for_file(path) if path else Library.default()


def document_path(ghenv):
    """The file path of the component's Grasshopper document, or ``None`` if it was never saved."""
    try:
        doc = ghenv.Component.OnPingDocument()
        return doc.FilePath if doc is not None and doc.FilePath else None
    except AttributeError:
        return None


def describe_library_item(item):
    """A readable summary of a library item: :func:`describe_buildup` for a buildup, its type and parameters otherwise."""
    from timber_design_populator import Buildup
    from timber_design_populator import JointDetailRules

    if isinstance(item, Buildup):
        return describe_buildup(item)
    if isinstance(item, JointDetailRules):
        return "\n".join(["{} rules".format(item.name)] + ["  {}".format(rule) for rule in item.rules])
    params = ", ".join("{}={!r}".format(k, v) for k, v in sorted(getattr(item, "__data__", {}).items()))
    return "{}({})".format(type(item).__name__, params)


def resolve_buildup(ghenv, buildup, library=None):
    """The Buildup given to ``CT: Create Populator``, or ``None`` (with an error on the component).

    Parameters
    ----------
    ghenv : object
        The component's ``ghenv``.
    buildup : :class:`~timber_design_populator.Buildup` or str
        From ``CT: Stud Wall Panel Type``, ``CT: Custom Panel Type``, ``CT: Library Item``, or the
        name of a buildup of *library*.
    library : :class:`~timber_design_populator.Library`, optional
        Default: :func:`component_library`.

    Returns
    -------
    :class:`~timber_design_populator.Buildup` or None
    """
    from compas.data import json_dumps
    from compas.data import json_loads

    from timber_design_populator import Buildup

    buildup = getattr(buildup, "Value", buildup)
    if isinstance(buildup, Buildup):
        return buildup
    if isinstance(buildup, str) and buildup.strip():
        try:
            return component_library(ghenv, library).get(buildup.strip(), "buildup")
        except KeyError as e:
            error(ghenv.Component, e.args[0])
            return None
    if type(buildup).__name__ == "Buildup" and hasattr(buildup, "__data__"):
        # made by a component that still holds an earlier import of the module (e.g. after the
        # modules were reloaded): re-create it with the current classes
        return json_loads(json_dumps(buildup))
    if buildup is None:
        error(ghenv.Component, "Give a buildup: from CT: Stud Wall Panel Type, CT: Custom Panel Type or CT: Panel Type From JSON.")
    else:
        error(ghenv.Component, "{!r} is not a Buildup: make one with a buildup component (a library type: CT: Panel Type From JSON).".format(buildup))
    return None


def describe_buildup(buildup):
    """A readable summary of *buildup*: thickness, source, layers, agents and detail sets."""
    lines = ["{} {} ({})".format(buildup.name, getattr(buildup, "category", ""), "{} thick".format(buildup.thickness) if buildup.thickness else "fills the panel")]
    if buildup.reference:
        lines.append("after: " + ", ".join(str(v) for v in buildup.reference.values()))

    def walk(defs, depth):
        for d in defs:
            extras = ", ".join("{}: {}".format(k, v) for k, v in sorted(d.attributes.items()))
            text = "{}{} {} {}".format("  " * depth, d.name, d.thickness if d.thickness is not None else "(fill)", d.material or "")
            lines.append((text + (" [{}]".format(extras) if extras else "")).rstrip())
            walk(d.sublayer_defs, depth + 1)

    walk(buildup.layer_structure.layer_defs, 1)
    for agent in buildup.agents:
        lines.append("  {} on {}".format(type(agent).__name__, agent.layer_path))
    for feature_type, detail_set in buildup.default_detail_sets.items():
        lines.append("  {} -> {}".format(feature_type.__name__, detail_set if isinstance(detail_set, str) else type(detail_set).__name__))
    return "\n".join(lines)


def feature_defaults_by_type(defaults):
    """Key populator default detail sets by the feature types they build.

    A detail set declares ``FEATURE_TYPES`` (it may build several).  Later entries win for the
    same type.

    Parameters
    ----------
    defaults : list
        Detail sets, e.g. from ``CT: Detail Agent Set``.

    Returns
    -------
    dict[type, :class:`~timber_design_populator.detail_sets.DetailAgentSet`] or None
    """
    result = {}
    for item in defaults or []:
        item = getattr(item, "Value", item)  # CPython GH does not unwrap custom objects
        if item is None:
            continue
        for feature_type in getattr(item, "FEATURE_TYPES", None) or ():
            result[feature_type] = item
    return result or None


# ------------------------------------------------------------------
# panel joint rules
# ------------------------------------------------------------------

# constructor arguments a joint rule fills itself, not offered as joint flags
_PANEL_JOINT_STANDARD_ARGS = ("panel_a", "panel_b", "topology", "a_segment_index", "b_segment_index", "key", "frame")


def panel_joint_classes(topology=None, max_element_count=None):
    """Concrete panel joints offered by the panel joint rule components, by class name.

    Lists the joints of :mod:`archkit.connections`.  How a joint is built inside the
    panels is its ``detail`` (see :func:`panel_joint_detail_classes`), not its class.

    Parameters
    ----------
    topology : int, optional
        Only joints whose ``SUPPORTED_TOPOLOGY`` is this one.  Unset: any joint with a topology.
    max_element_count : int, optional
        Only joints with this ``MAX_ELEMENT_COUNT``.

    Returns
    -------
    dict[str, type]
    """
    import archkit.connections as arch_connections
    from archkit.connections import PanelJoint

    result = {}
    for name in dir(arch_connections):
        cls = getattr(arch_connections, name)
        if not (isinstance(cls, type) and issubclass(cls, PanelJoint) and cls is not PanelJoint):
            continue
        supported = getattr(cls, "SUPPORTED_TOPOLOGY", 0)
        if not supported or (topology is not None and supported != topology):
            continue
        if max_element_count is not None and getattr(cls, "MAX_ELEMENT_COUNT", 0) != max_element_count:
            continue
        result[cls.__name__] = cls
    return result


def panel_joint_detail_classes():
    """Concrete panel joint details offered by ``CT: Panel Joint Detail``, by class name.

    The subclasses of :class:`~timber_design_populator.PanelJointDetail` (recursively), so a
    detail defined elsewhere appears once its module is imported.

    Returns
    -------
    dict[str, type]
    """
    import inspect

    from timber_design_populator.panel_joint_details import PanelJointDetail

    result = {}

    def walk(cls):
        for subclass in cls.__subclasses__():
            # a base class that only groups details (e.g. BeamPanelJointDetail) says so with ABSTRACT = True
            if not inspect.isabstract(subclass) and not subclass.__dict__.get("ABSTRACT", False):
                result[subclass.__name__] = subclass
            walk(subclass)

    walk(PanelJointDetail)
    return result


def panel_joint_flag_names(joint_type):
    """The constructor arguments of *joint_type* a rule passes on to the joint (e.g. ``detail``)."""
    import inspect

    return [name for name in inspect.getfullargspec(joint_type.__init__).args[1:] if name not in _PANEL_JOINT_STANDARD_ARGS]


def kwargs_by_input_name(ghenv, args, names):
    """``{input name: value}`` for the inputs named in *names* that have a value.

    Maps by name, not position, so inputs may be in any order (e.g. after switching joint types).
    """
    accepted = set(names)
    return {param.Name: val for param, val in zip(ghenv.Component.Params.Input, args) if val is not None and param.Name in accepted}


#: Deprecated: :func:`resolve_buildup`.
resolve_panel_type = resolve_buildup

#: Deprecated: :func:`describe_buildup`.
describe_panel_type = describe_buildup
