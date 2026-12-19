# Living Proof Robot

Python interfaces and deterministic test doubles for robot implementations. The contract covers robot inputs, supported capabilities, and observations. It does not run a simulator or grade a trial.

[Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) can use this contract without hardware or vendor SDKs. [Unitree G1](https://github.com/Living-Proof-Labs/livingproof-unitree-g1), [Unitree Go1](https://github.com/Living-Proof-Labs/livingproof-unitree-go1), and [Booster T1](https://github.com/Living-Proof-Labs/livingproof-booster-t1) are implementation targets. The separate [simulator contract](https://github.com/Living-Proof-Labs/livingproof-sim) owns simulation execution.

The package includes `Robot` and an in-memory `FakeRobot`. Once installed with Living Proof, run `livingproof robot probe-fake` to see a sample observation without hardware.

`load_robot("mock")` returns a fresh `FakeRobot`. Providers register a name in the `livingproof.robots` entry-point group as `module:object`, a callable with no arguments that returns a `Robot`. `available_robots()` lists installed names without importing them. `load_robot` raises `RobotResolutionError` for an invalid or unknown name, when more than one distribution provides a name, or when a provider fails to load or does not return a `Robot`. An unknown name includes the installed names, sorted, or says that none are installed.

## Schemas

The JSON Schemas under [`src/livingproof_robot/schema/`](src/livingproof_robot/schema/) are the source of truth for the contract's data. They ship in the wheel, reject unknown keys, and each has a stable `$id` under `https://github.com/Living-Proof-Labs/livingproof-robot/schema/` (a name, not an address).

- `robot-model.schema.json` is the `RobotModel.to_config()` mapping, which is also the simulator setup config's `robot_model`. `validate_model(model)` takes a `RobotModel` or that mapping and raises `RobotSchemaError` naming the bad key or value.
- `command.schema.json` is the trial command `control(sensors, command)` receives: only `velocity_command`, `[vx, vy, yaw rate]` in m/s, m/s and rad/s in the robot's base frame (x forward, y left, z up); absent means zero. `validate_command(command)`.
- `apply-inputs.schema.json` is what `apply(inputs)` takes: the same mapping as the command. `validate_apply_inputs(inputs)`.
- `control-targets.schema.json` is what `control` returns: actuator name to a finite number in the actuator's unit (rad for a position actuator); its bounds refuse infinity and a number too large for a double. `validate_targets(targets, model)` also refuses NaN, +inf, -inf and an int too large for a float (such as `10**400`), naming the target, with or without `model`, and with `model` rejects a name that is not one of the model's actuators.
- `observation-values.schema.json` is `observe().values`: optional `tick`, `actuator_targets` (the one name for targets in an observation) and `standing`. `validate_observation_values(observation)`. The simulator's step observation (the `sensors` `control` receives) is owned by livingproof-sim.

Every validate function raises `RobotSchemaError` (a `ValueError`) naming the bad key or value, and rejects NaN and infinite numbers. `FakeRobot` validates its model and observation when built, every `apply` input and `control` command, and the observation `observe` returns.

Another package references a schema by its `$id` (`ROBOT_MODEL_SCHEMA_ID`), for example `{"$ref": "https://github.com/Living-Proof-Labs/livingproof-robot/schema/robot-model.schema.json"}`, and validates with `registry=schema_registry()` (a `referencing.Registry`), or adds `livingproof_robot.schemas.schema_resources()` to its own registry. `robot_schema(name)` returns a schema document.

## Use with a simulator

A robot that also runs in a simulator implements the optional `ControllableRobot` protocol, which adds two methods:

- `model()` returns a `RobotModel`, a description of the model file the robot ships: `format` (for example `"mjcf"`), `path`, `sha256`, `base_body`, `keyframe` (a named keyframe to start from, or `None`), `actuators`, `sensors` and `control_dt_s`. `RobotModel.to_config()` returns the plain mapping the [simulator contract](https://github.com/Living-Proof-Labs/livingproof-sim) takes under `robot_model` in its setup config, with the same keys.
- `control(sensors, command)` receives the simulator's step observation `values` as `sensors` and the trial's command (possibly empty), and returns a mapping from actuator name to target. It is called once per control period, in order.

The robot knows nothing about the simulator: it describes its model as data and computes targets from plain values. A robot that has only `capabilities`, `apply` and `observe` stays a valid `Robot` and still loads through `load_robot`. `FakeRobot` implements both methods: by default its model has `format="mock"`, an empty path, a 64-zero `sha256`, one actuator `mock-joint`, no sensors and `control_dt_s=0.02` (pass `model=` to use another), and `control` returns `0.0` for every actuator and records each `(sensors, command)` in `control_calls`.

## Packaged scenario configs

Robot adapter packages distribute scenario verification configs inside their wheel and expose them under the `livingproof.robot_scenarios` entry-point group (keyed by the `livingproof.robots` entry-point name, returning a `Traversable` directory of flat `<scenario-id>.json` files). This lets each robot keep its own internal data directory layout while giving downstream consumers one discovery API (`available_scenario_robots()`, `available_scenarios(robot)`, `load_scenario_config(robot, scenario_id)`, `load_scenario_configs(robot)`, `validate_scenario_config(scenario_id, config)`, and `validate_scenario_configs(robot)`). Adapters that do not yet register `livingproof.robot_scenarios` (including `mock`) stay valid and report no packaged scenarios.

See [`docs/scenarios.md`](docs/scenarios.md) for the full contract, packaging examples, envelope rules, and conformance testing guidance.
