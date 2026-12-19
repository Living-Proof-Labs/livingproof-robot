# Living Proof Robot

Robot interfaces and deterministic test doubles.

Start with the [repository overview](../README.md) for current scope and usage.
A robot used with a simulator also implements the optional `ControllableRobot`
protocol: `model()` returns a `RobotModel` for the simulator's `robot_model`
setup key, and `control(sensors, command)` returns actuator targets each control
period. A robot with only the original `Robot` methods remains valid.
The JSON Schemas shipped in the package (`livingproof_robot/schema/`) are the
source of truth for this data; see the README's Schemas section.
Robot packages that ship scenario verification configs register them under
`livingproof.robot_scenarios`; see
[Packaged scenario verification configs](scenarios.md).
This manual is a boilerplate scaffold; detailed guides and generated references
will be added as the repository matures.

- [Documentation home](https://docs.livingprooflabs.com/)
- [Packaged scenario verification configs](scenarios.md)
- [Contribute](contribute.md)
