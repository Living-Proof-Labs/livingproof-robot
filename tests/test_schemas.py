# SPDX-License-Identifier: Apache-2.0
"""The robot model schema and validate_model (#25)."""

import copy

import pytest
from jsonschema import Draft202012Validator

from livingproof_robot import (
    ROBOT_MODEL_SCHEMA_ID,
    FakeRobot,
    RobotModel,
    RobotSchemaError,
    robot_schema,
    robot_schemas,
    schema_registry,
    validate_model,
)
from livingproof_robot.schemas import schema_resources

# The G1 model as livingproof-unitree-g1 describes it (lpl_g1.robot.G1Robot.model()):
# the 29 actuators of configurations/playground.json, in policy order.
G1_ACTUATORS = (
    "left_hip_pitch_joint",
    "left_hip_roll_joint",
    "left_hip_yaw_joint",
    "left_knee_joint",
    "left_ankle_pitch_joint",
    "left_ankle_roll_joint",
    "right_hip_pitch_joint",
    "right_hip_roll_joint",
    "right_hip_yaw_joint",
    "right_knee_joint",
    "right_ankle_pitch_joint",
    "right_ankle_roll_joint",
    "waist_yaw_joint",
    "waist_roll_joint",
    "waist_pitch_joint",
    "left_shoulder_pitch_joint",
    "left_shoulder_roll_joint",
    "left_shoulder_yaw_joint",
    "left_elbow_joint",
    "left_wrist_roll_joint",
    "left_wrist_pitch_joint",
    "left_wrist_yaw_joint",
    "right_shoulder_pitch_joint",
    "right_shoulder_roll_joint",
    "right_shoulder_yaw_joint",
    "right_elbow_joint",
    "right_wrist_roll_joint",
    "right_wrist_pitch_joint",
    "right_wrist_yaw_joint",
)


def g1_model() -> RobotModel:
    return RobotModel(
        format="mjcf",
        path="/runtime/.cache/g1-model/" + "ab" * 32 + ".xml",
        sha256="ab" * 32,
        base_body="pelvis",
        keyframe="knees_bent",
        actuators=G1_ACTUATORS,
        sensors=("local_linvel_pelvis", "gyro_pelvis", "orientation_pelvis"),
        control_dt_s=0.02,
    )


def g1_config() -> dict:
    return g1_model().to_config()


def test_a_real_robot_model_passes():
    validate_model(g1_model())
    validate_model(g1_config())


def test_the_fake_robots_default_mock_model_passes():
    validate_model(FakeRobot().model())


def test_a_model_without_a_keyframe_or_sensors_passes():
    validate_model({**g1_config(), "keyframe": None, "sensors": []})


def test_an_unknown_key_is_rejected_and_named():
    with pytest.raises(RobotSchemaError, match="'mass' was unexpected"):
        validate_model({**g1_config(), "mass": 35.0})


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"sha256": "AB" * 32}, r"robot_model\['sha256'\]"),
        ({"sha256": "ab" * 31}, r"robot_model\['sha256'\]"),
        ({"format": "mjb"}, r"robot_model\['format'\]"),
        ({"actuators": []}, r"robot_model\['actuators'\]"),
        ({"actuators": ["a", "a"]}, r"robot_model\['actuators'\]"),
        ({"actuators": ["a", ""]}, r"robot_model\['actuators'\]\[1\]"),
        ({"sensors": "gyro"}, r"robot_model\['sensors'\]"),
        ({"control_dt_s": 0}, r"robot_model\['control_dt_s'\]"),
        ({"control_dt_s": "0.02"}, r"robot_model\['control_dt_s'\]"),
        ({"base_body": ""}, r"robot_model\['base_body'\]"),
        ({"keyframe": ""}, r"robot_model\['keyframe'\]"),
        ({"path": ""}, r"robot_model\['path'\]"),
    ],
)
def test_a_bad_value_is_rejected_and_named(change, message):
    with pytest.raises(RobotSchemaError, match=message):
        validate_model({**g1_config(), **change})


def test_only_a_mock_model_may_have_an_empty_path():
    validate_model({**g1_config(), "format": "mock", "path": ""})


@pytest.mark.parametrize("key", sorted(g1_config()))
def test_every_key_is_required(key):
    config = g1_config()
    del config[key]
    with pytest.raises(RobotSchemaError, match=f"'{key}' is a required property"):
        validate_model(config)


def test_a_non_mapping_is_rejected():
    with pytest.raises(RobotSchemaError, match="is not of type 'object'"):
        validate_model(["mjcf"])


def test_the_schema_is_package_data_with_a_stable_id():
    schema = robot_schema("robot-model")
    assert schema["$id"] == ROBOT_MODEL_SCHEMA_ID
    assert ROBOT_MODEL_SCHEMA_ID == (
        "https://github.com/Living-Proof-Labs/livingproof-robot/schema/robot-model.schema.json"
    )
    assert robot_schemas()[ROBOT_MODEL_SCHEMA_ID] == schema
    Draft202012Validator.check_schema(schema)


def test_robot_schema_returns_a_fresh_copy_and_refuses_an_unknown_name():
    robot_schema("robot-model")["properties"].clear()
    assert "sha256" in robot_schema("robot-model")["properties"]
    with pytest.raises(ValueError, match="no robot schema named 'robot'"):
        robot_schema("robot")


# How another package (livingproof-sim#30's setup config) references the model schema.
SETUP = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "properties": {"robot_model": {"$ref": ROBOT_MODEL_SCHEMA_ID}},
}


def test_another_schema_refs_the_model_schema_through_the_registry():
    validator = Draft202012Validator(SETUP, registry=schema_registry())
    assert list(validator.iter_errors({"robot_model": g1_config()})) == []
    (error,) = validator.iter_errors({"robot_model": {**g1_config(), "mass": 1}})
    assert list(error.absolute_path) == ["robot_model"]
    assert "'mass' was unexpected" in error.message


def test_the_resources_can_join_another_packages_registry():
    from referencing import Registry

    combined = Registry().with_resources(schema_resources())
    validator = Draft202012Validator(SETUP, registry=combined)
    bad = copy.deepcopy({"robot_model": g1_config()})
    bad["robot_model"]["sha256"] = "x"
    assert [list(e.absolute_path) for e in validator.iter_errors(bad)] == [
        ["robot_model", "sha256"]
    ]
