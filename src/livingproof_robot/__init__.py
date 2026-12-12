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
from livingproof_robot.schemas import (
    ROBOT_MODEL_SCHEMA_ID,
    RobotSchemaError,
    robot_schema,
    robot_schemas,
    schema_registry,
    validate_model,
)

try:
    __version__ = version("livingproof-robot")
except PackageNotFoundError:
    __version__ = "0.1.dev0"

__all__ = [
    "ROBOT_MODEL_SCHEMA_ID",
    "ControllableRobot",
    "FakeRobot",
    "Robot",
    "RobotCapability",
    "RobotModel",
    "RobotObservation",
    "RobotResolutionError",
    "RobotSchemaError",
    "__version__",
    "available_robots",
    "load_robot",
    "robot_schema",
    "robot_schemas",
    "schema_registry",
    "validate_model",
]
