# Living Proof Robot

Python interfaces and deterministic test doubles for robot implementations. The contract covers robot inputs, supported capabilities, and observations. It does not run a simulator or grade a trial.

[Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) can use this contract without hardware or vendor SDKs. [Unitree G1](https://github.com/Living-Proof-Labs/livingproof-unitree-g1), [Unitree Go1](https://github.com/Living-Proof-Labs/livingproof-unitree-go1), and [Booster T1](https://github.com/Living-Proof-Labs/livingproof-booster-t1) are implementation targets. The separate [simulator contract](https://github.com/Living-Proof-Labs/livingproof-sim) owns simulation execution.

The package includes `Robot` and an in-memory `FakeRobot`. Once installed with Living Proof, run `livingproof robot probe-fake` to see a sample observation without hardware.

`load_robot("mock")` returns a fresh `FakeRobot`. Providers register a name in the `livingproof.robots` entry-point group as `module:object`, a callable with no arguments that returns a `Robot`. `available_robots()` lists installed names without importing them. `load_robot` raises `RobotResolutionError` for an invalid or unknown name, when more than one distribution provides a name, or when a provider fails to load or does not return a `Robot`. An unknown name includes the installed names, sorted, or says that none are installed.
