# Living Proof Robot

Python interfaces and deterministic test doubles for robot implementations. The contract covers robot inputs, supported capabilities, and observations. It does not run a simulator or grade a trial.

[Verifier](https://github.com/Living-Proof-Labs/livingproof-verifier) tests against this contract without needing hardware or vendor SDKs. [Unitree G1](https://github.com/Living-Proof-Labs/livingproof-unitree-g1), [Unitree Go1](https://github.com/Living-Proof-Labs/livingproof-unitree-go1), and [Booster T1](https://github.com/Living-Proof-Labs/livingproof-booster-t1) are implementation targets. The separate [simulator contract](https://github.com/Living-Proof-Labs/livingproof-sim) owns simulation execution.

Status: scope only; interfaces and test doubles are not yet implemented.
