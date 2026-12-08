# Living Proof Robot

Python interfaces and deterministic test doubles for robot implementations. The contract covers robot inputs, supported capabilities, and observations. It does not run a simulator or grade a trial.

[Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) can use this contract without hardware or vendor SDKs. [Unitree G1](https://github.com/Living-Proof-Labs/livingproof-unitree-g1), [Unitree Go1](https://github.com/Living-Proof-Labs/livingproof-unitree-go1), and [Booster T1](https://github.com/Living-Proof-Labs/livingproof-booster-t1) are implementation targets. The separate [simulator contract](https://github.com/Living-Proof-Labs/livingproof-sim) owns simulation execution.

The package includes `Robot` and an in-memory `FakeRobot`. Once installed with Living Proof, run `livingproof robot probe-fake` to see a sample observation without hardware.
