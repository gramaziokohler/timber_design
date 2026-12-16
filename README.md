# timber_design

Automation toolkit for the design of timber structures based on COMPAS timber.

The `timber_design` distribution contains three top-level packages:

| Package | Contents |
|---|---|
| [`timber_design_rules`](src/timber_design_rules) | Joint-rule workflow (`DirectRule`, `CategoryRule`, `TopologyRule`, `CompositeRule`, `JointRuleSolver`) |
| [`timber_design_populator`](src/timber_design_populator) | `PanelPopulator`, populator agents, 2D connection solver (depends on `timber_design_rules`) |
| [`timber_design_gh`](src/timber_design_gh) | Grasshopper helpers and the sources of the **compas_timber** and **timber_arch** Yak packages |

The architectural elements (`Panel`, `Layer`/`LayerStructure`, panel features, panel joints and `ArchModel`) live in
the separate **archkit** package. Both archkit and compas_timber build on **compas_joining**
(placeholder name), which provides the element-agnostic joinery, so an `ArchModel` holds panels together with
compas_timber beams and plates.
The Grasshopper components that only need archkit (the panel components, layer structures and panel features) are in
archkit's `archkit_gh` package and its **archkit** Yak package; the **timber_arch** package here needs it installed.

## Installation

Stable releases can be installed from PyPI.

```bash
pip install timber_design
```

In Rhino 8, install the `compas_timber` package (core components) from the Package Manager, and additionally
`timber_arch` for the panel components (panels, layer structures, features, panel joints and the populator). `timber_arch` requires `compas_timber`.

To install the latest version for development, do:

```bash
git clone https://github.com/gramaziokohler/timber_design.git
cd timber_design
pip install -e ".[dev]"
```

Grasshopper tasks:

```bash
invoke build-gh-components --target compas_timber|timber_arch  # build .ghuser files into src/timber_design_gh/ghuser/<package>
invoke install-gh-components                                   # build, then install them into UserObjects/<package>
invoke update-gh-headers --target compas_timber|timber_arch    # rewrite `# r:` headers (use --dev for the local src folder)
invoke yakerize-gh --target compas_timber|timber_arch          # build a Yak package
```

## Documentation

For further "getting started" instructions, a tutorial, examples, and an API reference,
please check out the online documentation here: [timber_design docs](https://gramaziokohler.github.io/timber_design)

## Issue Tracker

If you find a bug or if you have a problem with running the code, please file an issue on the [Issue Tracker](https://github.com/gramaziokohler/timber_design/issues).
