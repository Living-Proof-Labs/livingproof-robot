# SPDX-License-Identifier: Apache-2.0
"""Python interfaces and deterministic test doubles for robot implementations."""

from importlib.metadata import PackageNotFoundError, version

from livingproof_robot.contract import FakeRobot, Robot, RobotCapability, RobotObservation

try:
    __version__ = version("livingproof-robot")
except PackageNotFoundError:
    __version__ = "0.1.dev0"

__all__ = ["FakeRobot", "Robot", "RobotCapability", "RobotObservation", "__version__"]
