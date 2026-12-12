# SPDX-License-Identifier: Apache-2.0
from livingproof_robot import FakeRobot, Robot, RobotCapability, RobotObservation


def test_fake_robot_satisfies_protocol():
    fake = FakeRobot()
    assert isinstance(fake, Robot)


def test_fake_robot_capabilities_apply_and_observe():
    caps = [RobotCapability(name="walk", version="2.0")]
    obs = RobotObservation(time_s=0.5, values={"tick": 4, "actuator_targets": {"mock-joint": 0.4}})
    fake = FakeRobot(declared_capabilities=caps, observation=obs)

    assert fake.capabilities() == caps
    fake.apply({"velocity_command": [0.4, 0.0, 0.0]})
    assert fake.applied_inputs == [{"velocity_command": [0.4, 0.0, 0.0]}]
    assert fake.observe() == obs
