# Packaged scenario verification configs

Robot adapter packages distribute their scenario verification configs inside the
installed Python wheel and expose them through the `livingproof.robot_scenarios`
entry-point group. Downstream tools such as `release-qualification`,
`livingproof-verifier`, and `verification-report-template` can then load configs
straight from the installed robot package instead of keeping duplicate copies.

Each robot repository keeps its own internal source layout (for example
`_runtime_data/` in Unitree G1 and Booster T1, or `_data/` in Unitree Go1).
The contract standardizes only the entry point, flat directory layout, file
naming, and minimal JSON envelope.

## Adapter contract

1. **Register an entry point** in `pyproject.toml` under
   `livingproof.robot_scenarios`, using the same robot name as
   `livingproof.robots` (matching `[a-z][a-z0-9-]*`):

   ```toml
   [project.entry-points."livingproof.robot_scenarios"]
   g1 = "lpl_g1.scenarios:scenario_configs_dir"
   ```

   Because entries are keyed by robot name, a future vendor package can expose
   more than one robot from a single distribution:

   ```toml
   [project.entry-points."livingproof.robot_scenarios"]
   g1 = "lpl_unitree.scenarios:g1_scenario_configs_dir"
   go1 = "lpl_unitree.scenarios:go1_scenario_configs_dir"
   ```

2. **Return a directory resource** from a zero-argument callable. Return a
   `pathlib.Path` or an `importlib.resources.abc.Traversable` (for example from
   `importlib.resources.files(...)`). The data directory does not need an
   `__init__.py`:

   ```python
   from importlib import resources
   from importlib.resources.abc import Traversable


   def scenario_configs_dir() -> Traversable:
       return resources.files("lpl_g1") / "_runtime_data" / "scenarios"
   ```

   Include the scenario directory in both the wheel (`force-include` if it lives
   outside the Python package) and the source distribution (`only-include` when
   the source distribution lists files explicitly).

3. **Keep a flat `<scenario-id>.json` layout.** Every `.json` file directly in
   the returned directory corresponds to one scenario identifier matching
   `[a-z][a-z0-9-]*` (for example `walk-hallway.json` and
   `walk-corner-left.json`). Subdirectories are not searched. Symlinks and
   paths escaping the directory are rejected. Non-JSON files such as a
   `README.md` are ignored.

4. **Provide a valid JSON envelope.** Each `<scenario-id>.json` file must be
   valid UTF-8 JSON with no duplicate keys and no non-finite constants (`NaN`,
   `Infinity`, `-Infinity`), containing:
   - `"format"`: a non-empty string (for example
     `"livingproof-verifier-config/2.0.0"`).
   - `"trial"`: a JSON object.
   - `"trial.scenario"` (when present): either `"<scenario-id>"` or
     `"<scenario-id>@<version>"` with a non-empty version suffix.

   All other keys (such as `trial.world`, `trial.configuration`,
   `trial.duration_s`, `trial.command`, and `evaluators`) are preserved without
   interpretation. Full verifier configuration validation stays in
   `livingproof-verifier`.

5. **Stay independent of runtime initialization.** Providers should avoid
   loading robot controllers, model weights, or simulator packages when
   returning the directory resource.

## Discovery and loading

`livingproof_robot` exports the discovery and validation helpers:

- `SCENARIO_CONFIGS_GROUP` — the entry-point group name
  (`"livingproof.robot_scenarios"`).
- `available_scenario_robots()` — sorted list of installed robot names that
  register `livingproof.robot_scenarios`, read from distribution metadata
  without importing providers.
- `available_scenarios(robot)` — sorted list of packaged scenario identifiers
  for `robot`.
- `load_scenario_config(robot, scenario_id)` — return a freshly parsed and
  validated dictionary for one scenario.
- `load_scenario_configs(robot)` — return a `{scenario_id: config}` mapping
  sorted by scenario identifier.
- `validate_scenario_config(scenario_id, config)` — validate one decoded
  mapping against the minimal envelope.
- `validate_scenario_configs(robot)` — conformance helper for robot packages
  and tests.
- `RobotScenarioConfigError` — `LookupError` subclass raised on invalid names,
  duplicate providers, missing configs, unreadable files, path violations, or
  invalid envelopes.

```python
from livingproof_robot import (
    available_scenario_robots,
    available_scenarios,
    load_scenario_config,
)

for robot in available_scenario_robots():
    for scenario_id in available_scenarios(robot):
        config = load_scenario_config(robot, scenario_id)
        print(robot, scenario_id, config["format"])
```

## Backwards compatibility

Existing robot adapters that register only `livingproof.robots` (including
`mock`) remain valid without changes:

- `available_scenarios(robot)` returns `[]` for an installed robot that does not
  register `livingproof.robot_scenarios`.
- `load_scenario_configs(robot)` returns `{}` for that robot.
- `load_scenario_config(robot, scenario_id)` raises `RobotScenarioConfigError`
  naming `livingproof.robot_scenarios` and listing robots that do provide
  packaged configs.
- An unknown robot name (absent from both `livingproof.robots` and
  `livingproof.robot_scenarios`) raises `RobotScenarioConfigError` listing
  installed robots.

## Conformance testing for robot adapters

Call `validate_scenario_configs("<robot>")` in the robot repository's wheel
installation test so CI verifies that the installed wheel actually ships its
scenario configs and satisfies this contract:

```python
from livingproof_robot import validate_scenario_configs

configs = validate_scenario_configs("g1")
assert "walk-hallway" in configs
```

Unlike `available_scenarios`, `validate_scenario_configs` fails when the robot
does not register `livingproof.robot_scenarios` or ships zero `.json` scenario
files.
