# Living Proof Robot

Python interfaces and deterministic test doubles for robot implementations. The contract covers robot inputs, supported capabilities, and observations. It does not run a simulator or grade a trial.

[Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) can use this contract without hardware or vendor SDKs. [Unitree G1](https://github.com/Living-Proof-Labs/livingproof-unitree-g1), [Unitree Go1](https://github.com/Living-Proof-Labs/livingproof-unitree-go1), and [Booster T1](https://github.com/Living-Proof-Labs/livingproof-booster-t1) are implementation targets. The separate [simulator contract](https://github.com/Living-Proof-Labs/livingproof-sim) owns simulation execution.

The package includes `Robot` and an in-memory `FakeRobot`. Once installed with Living Proof, run `livingproof robot probe-fake` to see a sample observation without hardware.

`load_robot("mock")` returns a fresh `FakeRobot`. Providers register a name in the `livingproof.robots` entry-point group as `module:object`, a callable with no arguments that returns a `Robot`. `available_robots()` lists installed names without importing them. `load_robot` raises `RobotResolutionError` for an invalid or unknown name, when more than one distribution provides a name, or when a provider fails to load or does not return a `Robot`. An unknown name includes the installed names, sorted, or says that none are installed.

## Use with a simulator

A robot that also runs in a simulator implements the optional `ControllableRobot` protocol, which adds two methods:

- `model()` returns a `RobotModel`, a description of the model file the robot ships: `format` (for example `"mjcf"`), `path`, `sha256`, `base_body`, `keyframe` (a named keyframe to start from, or `None`), `actuators`, `sensors` and `control_dt_s`. `RobotModel.to_config()` returns the plain mapping the [simulator contract](https://github.com/Living-Proof-Labs/livingproof-sim) takes under `robot_model` in its setup config, with the same keys.
- `control(sensors, command)` receives the simulator's step observation `values` as `sensors` and the trial's command (possibly empty), and returns a mapping from actuator name to target. It is called once per control period, in order.

The robot knows nothing about the simulator: it describes its model as data and computes targets from plain values. A robot that has only `capabilities`, `apply` and `observe` stays a valid `Robot` and still loads through `load_robot`. `FakeRobot` implements both methods: by default its model has `format="mock"`, an empty path, a 64-zero `sha256`, one actuator `mock-joint`, no sensors and `control_dt_s=0.02` (pass `model=` to use another), and `control` returns `0.0` for every actuator and records each `(sensors, command)` in `control_calls`.
