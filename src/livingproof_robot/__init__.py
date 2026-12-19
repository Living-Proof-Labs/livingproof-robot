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
from livingproof_robot.scenarios import (
    SCENARIO_CONFIGS_GROUP,
    RobotScenarioConfigError,
    available_scenario_robots,
    available_scenarios,
    load_scenario_config,
    load_scenario_configs,
    validate_scenario_config,
    validate_scenario_configs,
)
from livingproof_robot.schemas import (
    APPLY_INPUTS_SCHEMA_ID,
    COMMAND_SCHEMA_ID,
    CONTROL_TARGETS_SCHEMA_ID,
    OBSERVATION_VALUES_SCHEMA_ID,
    ROBOT_MODEL_SCHEMA_ID,
    RobotSchemaError,
    robot_schema,
    robot_schemas,
    schema_registry,
    validate_apply_inputs,
    validate_command,
    validate_model,
    validate_observation_values,
    validate_targets,
)

try:
    __version__ = version("livingproof-robot")
except PackageNotFoundError:
    __version__ = "0.1.dev0"

__all__ = [
    "APPLY_INPUTS_SCHEMA_ID",
    "COMMAND_SCHEMA_ID",
    "CONTROL_TARGETS_SCHEMA_ID",
    "OBSERVATION_VALUES_SCHEMA_ID",
    "ROBOT_MODEL_SCHEMA_ID",
    "SCENARIO_CONFIGS_GROUP",
    "ControllableRobot",
    "FakeRobot",
    "Robot",
    "RobotCapability",
    "RobotModel",
    "RobotObservation",
    "RobotResolutionError",
    "RobotScenarioConfigError",
    "RobotSchemaError",
    "__version__",
    "available_robots",
    "available_scenario_robots",
    "available_scenarios",
    "load_robot",
    "load_scenario_config",
    "load_scenario_configs",
    "robot_schema",
    "robot_schemas",
    "schema_registry",
    "validate_apply_inputs",
    "validate_command",
    "validate_model",
    "validate_observation_values",
    "validate_scenario_config",
    "validate_scenario_configs",
    "validate_targets",
]
