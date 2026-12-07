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


class FakeRobot:
    """Deterministic in-memory test double implementing :class:`Robot`."""

    def __init__(
        self,
        declared_capabilities: list[RobotCapability] | None = None,
        observation: RobotObservation | None = None,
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
        self.applied_inputs: list[dict[str, Any]] = []

    def capabilities(self) -> list[RobotCapability]:
        return list(self._capabilities)

    def apply(self, inputs: dict[str, Any]) -> None:
        self.applied_inputs.append(dict(inputs))

    def observe(self) -> RobotObservation:
        return self._observation
