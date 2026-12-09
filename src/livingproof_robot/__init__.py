# SPDX-License-Identifier: Apache-2.0
"""Python interfaces and deterministic test doubles for robot implementations."""

from importlib.metadata import PackageNotFoundError, version

from livingproof_robot.contract import (
    ControllableRobot,
    FakeRobot,
    Robot,
    RobotCapability,
    RobotModel,
    RobotObservation,
)
from livingproof_robot.registry import RobotResolutionError, available_robots, load_robot

try:
    __version__ = version("livingproof-robot")
except PackageNotFoundError:
    __version__ = "0.1.dev0"

__all__ = [
    "ControllableRobot",
    "FakeRobot",
    "Robot",
    "RobotCapability",
    "RobotModel",
    "RobotObservation",
    "RobotResolutionError",
    "__version__",
    "available_robots",
    "load_robot",
]
