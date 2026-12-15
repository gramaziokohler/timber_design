# Installation

## User

!!! note
    While there are many similar tools, we recommend using `uv` to manage your Python environments.
    It can be installed from [here](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv venv <myenvname> --python 3.13
source <myenvname>/bin/activate
uv pip install timber_design
```

## Developer

If you wish to contribute to or modify timber_design, [fork the repository](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/working-with-forks/fork-a-repo) and clone the fork

```bash
git clone https://github.com/<yourgithub_username>/timber_design.git
cd timber_design
```

Create a new environment if necessary

```bash
uv venv <myenvname> --python 3.13
source <myenvname>/bin/activate
```

Install the package (`timber_design_rules`, `timber_design_populator` and `timber_design_gh`) in editable mode with its development dependencies

```bash
uv pip install -e ".[dev]"
```

Until they are released, compas_joining, comparch and the compas_timber version built on compas_joining are taken
from local clones next to this repository (see `[tool.uv.sources]` in `pyproject.toml`): `../compas_joining`,
`../comparch` and `../compas_timber_arch` (compas_timber, branch `compas_arch_rebased`). With pip, install them first:

```bash
pip install -e ../compas_joining -e ../compas_timber_arch -e ../comparch
```

To compile the Rhino8 Grasshopper components (core and the timber_arch add-on)

```bash
invoke build-gh-components            # or --target compas_timber / --target timber_arch
invoke install-gh-components          # build, then install them into Grasshopper's UserObjects/<package>
```
