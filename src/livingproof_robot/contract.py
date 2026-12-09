# SPDX-License-Identifier: Apache-2.0
"""Robot implementation contract and deterministic test double."""

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class RobotCapability:
    """Declared capability supported by a robot implementation."""

    name: str
    version: str = "1.0"


@dataclass(frozen=True)
class RobotObservation:
    """Single deterministic observation emitted by a robot."""

    time_s: float
    values: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class Robot(Protocol):
    """Contract for robot capabilities, inputs, and observations."""

    def capabilities(self) -> list[RobotCapability]:
        """Return declared capabilities supported by this robot."""

    def apply(self, inputs: dict[str, Any]) -> None:
        """Apply control or command inputs to the robot."""

    def observe(self) -> RobotObservation:
        """Read the current observation from the robot."""


_ZERO_SHA256 = "0" * 64


@dataclass(frozen=True)
class RobotModel:
    """Description of a model file a robot ships, for a simulator to spawn.

    This is data, not code. :meth:`to_config` returns the plain mapping the
    simulator's setup config documents under ``robot_model``.
    """

    format: str
    path: str
    sha256: str
    base_body: str
    keyframe: str | None
    actuators: tuple[str, ...]
    sensors: tuple[str, ...]
    control_dt_s: float

    def to_config(self) -> dict[str, Any]:
        """Return the ``robot_model`` setup-config mapping (same keys as the fields)."""
        return {
            "format": self.format,
            "path": self.path,
            "sha256": self.sha256,
            "base_body": self.base_body,
            "keyframe": self.keyframe,
            "actuators": list(self.actuators),
            "sensors": list(self.sensors),
            "control_dt_s": self.control_dt_s,
        }


@runtime_checkable
class ControllableRobot(Protocol):
    """Optional contract for a robot driven in a closed loop by a simulator.

    A :class:`Robot` that also has these two methods can be used with a
    simulator. ``Robot`` itself does not change.
    """

    def model(self) -> RobotModel:
        """Return the model the simulator should spawn for this robot."""

    def control(self, sensors: dict[str, Any], command: dict[str, Any]) -> dict[str, float]:
        """Return actuator targets (actuator name to target) for one control period.

        ``sensors`` is the simulator's step observation ``values``; ``command`` is
        the trial's command, possibly empty. Called once per control period, in
        order.
        """


def _default_model() -> RobotModel:
    return RobotModel(
        format="mock",
        path="",
        sha256=_ZERO_SHA256,
        base_body="base",
        keyframe=None,
        actuators=("mock-joint",),
        sensors=(),
        control_dt_s=0.02,
    )


class FakeRobot:
    """Deterministic in-memory test double implementing :class:`Robot` and
    :class:`ControllableRobot`."""

    def __init__(
        self,
        declared_capabilities: list[RobotCapability] | None = None,
        observation: RobotObservation | None = None,
        model: RobotModel | None = None,
    ) -> None:
        self._capabilities = (
            list(declared_capabilities)
            if declared_capabilities is not None
            else [RobotCapability(name="locomotion", version="1.0")]
        )
        self._observation = (
            observation
            if observation is not None
            else RobotObservation(time_s=0.0, values={"standing": True})
        )
        self._model = model if model is not None else _default_model()
        self.applied_inputs: list[dict[str, Any]] = []
        self.control_calls: list[tuple[dict[str, Any], dict[str, Any]]] = []

    def capabilities(self) -> list[RobotCapability]:
        return list(self._capabilities)

    def apply(self, inputs: dict[str, Any]) -> None:
        self.applied_inputs.append(dict(inputs))

    def observe(self) -> RobotObservation:
        return self._observation

    def model(self) -> RobotModel:
        return self._model

    def control(self, sensors: dict[str, Any], command: dict[str, Any]) -> dict[str, float]:
        self.control_calls.append((dict(sensors), dict(command)))
        return {actuator: 0.0 for actuator in self._model.actuators}
