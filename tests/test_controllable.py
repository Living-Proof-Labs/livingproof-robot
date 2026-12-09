# SPDX-License-Identifier: Apache-2.0
"""Optional closed-loop contract: RobotModel, ControllableRobot and the mock."""

import dataclasses
import sys
from pathlib import Path

import pytest

import livingproof_robot
from livingproof_robot import (
    ControllableRobot,
    FakeRobot,
    Robot,
    RobotCapability,
    RobotModel,
    RobotObservation,
    load_robot,
)

ROOT = Path(__file__).resolve().parents[1]
MODEL_KEYS = {
    "format",
    "path",
    "sha256",
    "base_body",
    "keyframe",
    "actuators",
    "sensors",
    "control_dt_s",
}


class ThreeMethodRobot:
    """A provider written against the original contract only."""

    def capabilities(self):
        return [RobotCapability(name="locomotion")]

    def apply(self, inputs):
        return None

    def observe(self):
        return RobotObservation(time_s=0.0)


class ModelOnly(ThreeMethodRobot):
    def model(self):
        return FakeRobot().model()


class ControlOnly(ThreeMethodRobot):
    def control(self, sensors, command):
        return {}


def _custom_model() -> RobotModel:
    return RobotModel(
        format="mjcf",
        path="/models/walker.xml",
        sha256="ab" * 32,
        base_body="pelvis",
        keyframe="stand",
        actuators=("left_hip", "right_hip"),
        sensors=("imu_gyro",),
        control_dt_s=0.005,
    )


def test_new_names_are_exported():
    for name in ("RobotModel", "ControllableRobot"):
        assert name in livingproof_robot.__all__
        assert hasattr(livingproof_robot, name)


def test_three_method_robot_is_still_a_robot_and_loads(monkeypatch, tmp_path):
    assert isinstance(ThreeMethodRobot(), Robot)
    assert not isinstance(ThreeMethodRobot(), ControllableRobot)
    (tmp_path / "legacy_provider.py").write_text(
        "from livingproof_robot import RobotCapability, RobotObservation\n"
        "class Legacy:\n"
        "    def capabilities(self):\n"
        "        return [RobotCapability(name='locomotion')]\n"
        "    def apply(self, inputs):\n"
        "        return None\n"
        "    def observe(self):\n"
        "        return RobotObservation(time_s=0.0)\n",
        encoding="utf-8",
    )
    info = tmp_path / "legacy_provider-1.0.dist-info"
    info.mkdir()
    info.joinpath("METADATA").write_text(
        "Metadata-Version: 2.1\nName: legacy-provider\nVersion: 1.0\n", encoding="utf-8"
    )
    info.joinpath("entry_points.txt").write_text(
        "[livingproof.robots]\nlegacy = legacy_provider:Legacy\n", encoding="utf-8"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "legacy_provider", raising=False)
    robot = load_robot("legacy")
    assert isinstance(robot, Robot)
    assert not isinstance(robot, ControllableRobot)


def test_fake_robot_is_controllable_and_still_a_robot():
    fake = FakeRobot()
    assert isinstance(fake, ControllableRobot)
    assert isinstance(fake, Robot)
    assert isinstance(load_robot("mock"), ControllableRobot)


@pytest.mark.parametrize("cls", [ThreeMethodRobot, ModelOnly, ControlOnly])
def test_robot_without_both_methods_is_not_controllable(cls):
    assert not isinstance(cls(), ControllableRobot)


def test_robot_model_fields_and_frozen():
    assert {f.name for f in dataclasses.fields(RobotModel)} == MODEL_KEYS
    with pytest.raises(dataclasses.FrozenInstanceError):
        _custom_model().path = "/elsewhere.xml"


def test_default_model_matches_the_contract():
    model = FakeRobot().model()
    assert model.format == "mock"
    assert model.path == ""
    assert model.sha256 == "0" * 64
    assert model.keyframe is None
    assert model.actuators == ("mock-joint",)
    assert model.sensors == ()
    assert model.control_dt_s == 0.02


def test_to_config_has_exactly_the_documented_keys():
    config = FakeRobot().model().to_config()
    assert set(config) == MODEL_KEYS
    assert config["format"] == "mock"
    assert config["actuators"] == ["mock-joint"]
    assert config["sensors"] == []
    assert config["control_dt_s"] == 0.02
    assert config["keyframe"] is None


def test_custom_model_round_trips():
    custom = _custom_model()
    fake = FakeRobot(model=custom)
    assert fake.model() is custom
    assert fake.model().to_config() == {
        "format": "mjcf",
        "path": "/models/walker.xml",
        "sha256": "ab" * 32,
        "base_body": "pelvis",
        "keyframe": "stand",
        "actuators": ["left_hip", "right_hip"],
        "sensors": ["imu_gyro"],
        "control_dt_s": 0.005,
    }


def test_control_returns_zero_per_actuator_and_records_call():
    fake = FakeRobot()
    sensors = {"sensors": {}}
    command = {"velocity_command": [0.5, 0, 0]}
    assert fake.control(sensors, command) == {"mock-joint": 0.0}
    assert fake.control_calls == [(sensors, command)]


def test_control_follows_custom_actuators_in_order():
    fake = FakeRobot(model=_custom_model())
    first = fake.control({"sensors": {"imu_gyro": [0.0, 0.0, 0.0]}}, {})
    second = fake.control({"sensors": {}}, {"velocity_command": [0.1, 0, 0]})
    assert list(first) == ["left_hip", "right_hip"]
    assert first == second == {"left_hip": 0.0, "right_hip": 0.0}
    assert fake.control_calls == [
        ({"sensors": {"imu_gyro": [0.0, 0.0, 0.0]}}, {}),
        ({"sensors": {}}, {"velocity_command": [0.1, 0, 0]}),
    ]


def test_control_calls_are_copies():
    fake = FakeRobot()
    sensors = {"sensors": {}}
    command = {"velocity_command": [0.5, 0, 0]}
    fake.control(sensors, command)
    sensors["late"] = True
    command["late"] = True
    assert fake.control_calls == [({"sensors": {}}, {"velocity_command": [0.5, 0, 0]})]


def test_readme_documents_the_optional_methods():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Use with a simulator", 1)[1]
    for term in ("ControllableRobot", "model()", "control(sensors, command)", "RobotModel"):
        assert term in section
    assert "to_config()" in section
    assert "robot_model" in section
    assert "stays a valid `Robot`" in section
