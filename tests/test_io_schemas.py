# SPDX-License-Identifier: Apache-2.0
"""The command, control targets, apply inputs and observation schemas, and FakeRobot (#25)."""

import json
import math
from decimal import Decimal

import numpy
import pytest
from jsonschema import Draft202012Validator

from livingproof_robot import (
    APPLY_INPUTS_SCHEMA_ID,
    COMMAND_SCHEMA_ID,
    CONTROL_TARGETS_SCHEMA_ID,
    OBSERVATION_VALUES_SCHEMA_ID,
    FakeRobot,
    RobotModel,
    RobotObservation,
    RobotSchemaError,
    robot_schema,
    robot_schemas,
    validate_apply_inputs,
    validate_command,
    validate_model,
    validate_observation_values,
    validate_targets,
)

GO1_ACTUATORS = (
    "FR_hip", "FR_thigh", "FR_calf", "FL_hip", "FL_thigh", "FL_calf",
    "RR_hip", "RR_thigh", "RR_calf", "RL_hip", "RL_thigh", "RL_calf",
)  # fmt: skip


def go1_model() -> RobotModel:
    return RobotModel(
        format="mjcf",
        path="/runtime/.cache/go1-model/" + "cd" * 32 + ".xml",
        sha256="cd" * 32,
        base_body="trunk",
        keyframe="home",
        actuators=GO1_ACTUATORS,
        sensors=("local_linvel", "gyro", "orientation"),
        control_dt_s=0.02,
    )


def go1_targets() -> dict[str, float]:
    return dict(zip(GO1_ACTUATORS, (0.1, 0.9, -1.8) * 4, strict=True))


# --- command -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        {"velocity_command": [0.5, 0, 0]},  # walk-hallway's command_speed 0.5 m/s
        {"velocity_command": (0.0, -0.2, 0.3)},
        {},
    ],
)
def test_a_real_command_passes(command):
    validate_command(command)


def test_a_command_with_an_unknown_key_is_rejected_and_named():
    with pytest.raises(RobotSchemaError, match="'gait' was unexpected"):
        validate_command({"gait": "walk"})


@pytest.mark.parametrize(
    "velocity",
    [[0.5, 0.0], [0.5, 0.0, 0.0, 0.0], ["0.5", 0, 0], [True, 0, 0], 0.5, [float("nan"), 0, 0]],
)
def test_a_bad_velocity_command_is_rejected(velocity):
    with pytest.raises(RobotSchemaError, match=r"command\['velocity_command'\]"):
        validate_command({"velocity_command": velocity})


@pytest.mark.parametrize("dtype", ["float16", "float32", "float64", "longdouble"])
@pytest.mark.parametrize("bad", ["nan", "inf", "-inf"])
def test_numpy_non_finite_scalars_are_rejected_like_float(dtype, bad):
    value = getattr(numpy, dtype)(bad)
    with pytest.raises(
        RobotSchemaError, match=r"command\['velocity_command'\]\[1\]: must be a finite"
    ):
        validate_command({"velocity_command": [0.5, value, 0.0]})
    with pytest.raises(RobotSchemaError, match=r"control_targets\['FR_hip'\]: must be a finite"):
        validate_targets({**go1_targets(), "FR_hip": value}, go1_model())


def test_finite_numpy_scalars_pass():
    validate_command({"velocity_command": [numpy.float32(0.5), numpy.float64(0.0), 0]})
    validate_targets({name: numpy.float32(0.1) for name in GO1_ACTUATORS}, go1_model())


def test_a_command_that_is_not_a_mapping_is_rejected():
    with pytest.raises(RobotSchemaError, match="is not of type 'object'"):
        validate_command([0.5, 0, 0])


# --- apply inputs ----------------------------------------------------------------------------


def test_real_apply_inputs_pass():
    validate_apply_inputs({"velocity_command": [0.0, 0.0, 0.0]})
    validate_apply_inputs({})


@pytest.mark.parametrize("key", ["vx", "anything"])
def test_apply_inputs_with_an_unknown_key_are_rejected_and_named(key):
    with pytest.raises(RobotSchemaError, match=f"apply_inputs: .*'{key}' was unexpected"):
        validate_apply_inputs({key: 1.0})


# --- control targets -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "model", [go1_model(), go1_model().to_config(), GO1_ACTUATORS, None], ids=str
)
def test_real_targets_pass(model):
    validate_targets(go1_targets(), model)
    validate_targets({}, model)


@pytest.mark.parametrize("model", [go1_model(), go1_model().to_config(), GO1_ACTUATORS])
def test_a_target_for_an_unknown_actuator_is_rejected_and_named(model):
    with pytest.raises(RobotSchemaError, match="'FR_knee' not among the model's actuators"):
        validate_targets({**go1_targets(), "FR_knee": 0.0}, model)


@pytest.mark.parametrize("value", ["0.1", None, True, [0.1], float("inf")])
def test_a_target_that_is_not_a_finite_number_is_rejected(value):
    with pytest.raises(RobotSchemaError, match=r"control_targets\['FR_hip'\]"):
        validate_targets({**go1_targets(), "FR_hip": value}, go1_model())


def test_targets_checked_against_a_bad_model_mapping_reject_the_model():
    with pytest.raises(RobotSchemaError, match="'mass' was unexpected"):
        validate_targets(go1_targets(), {**go1_model().to_config(), "mass": 12.0})


# --- observation values ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        {"actuator_targets": go1_targets(), "tick": 3},  # G1, Go1 and T1 observe()
        {"actuator_targets": {}, "tick": 0},
        {"tick": 1, "actuator_targets": go1_targets()},  # the verifier's robot observation
        {"standing": True},  # FakeRobot's default
        {},
    ],
)
def test_real_observation_values_pass(values):
    validate_observation_values(values)
    validate_observation_values(RobotObservation(time_s=0.06, values=values))


def test_targets_is_not_an_observation_key_only_actuator_targets_is():
    validate_observation_values({"tick": 1, "actuator_targets": go1_targets()})
    with pytest.raises(RobotSchemaError, match="'targets' was unexpected"):
        validate_observation_values({"tick": 1, "targets": go1_targets()})


def test_observation_values_with_an_unknown_key_are_rejected_and_named():
    with pytest.raises(RobotSchemaError, match="'velocity' was unexpected"):
        validate_observation_values({"tick": 1, "velocity": 0.5})


@pytest.mark.parametrize(
    ("values", "where"),
    [
        ({"tick": -1}, r"\['tick'\]"),
        ({"tick": True}, r"\['tick'\]"),
        ({"tick": 1.5}, r"\['tick'\]"),
        ({"actuator_targets": {"FR_hip": "x"}}, r"\['actuator_targets'\]\['FR_hip'\]"),
        ({"standing": "yes"}, r"\['standing'\]"),
    ],
)
def test_bad_observation_values_are_rejected(values, where):
    with pytest.raises(RobotSchemaError, match="observation_values" + where):
        validate_observation_values(values)


# --- the schemas ---------------------------------------------------------------------------


def test_every_schema_is_package_data_with_a_stable_id():
    ids = {
        "command": COMMAND_SCHEMA_ID,
        "control-targets": CONTROL_TARGETS_SCHEMA_ID,
        "apply-inputs": APPLY_INPUTS_SCHEMA_ID,
        "observation-values": OBSERVATION_VALUES_SCHEMA_ID,
    }
    base = "https://github.com/Living-Proof-Labs/livingproof-robot/schema/"
    for name, schema_id in ids.items():
        assert schema_id == f"{base}{name}.schema.json"
        schema = robot_schema(name)
        assert schema["$id"] == schema_id
        Draft202012Validator.check_schema(schema)
    assert set(ids.values()) < set(robot_schemas())


# --- FakeRobot validates on entry and exit --------------------------------------------------


def test_fake_robot_rejects_an_unknown_apply_input_and_records_nothing():
    fake = FakeRobot()
    with pytest.raises(RobotSchemaError, match="'vx' was unexpected"):
        fake.apply({"vx": 0.0})
    assert fake.applied_inputs == []


def test_fake_robot_rejects_an_unknown_command_key_and_records_nothing():
    fake = FakeRobot()
    with pytest.raises(RobotSchemaError, match="'gait' was unexpected"):
        fake.control({}, {"gait": "walk"})
    assert fake.control_calls == []


def test_fake_robot_accepts_a_real_command_and_returns_valid_targets():
    fake = FakeRobot(model=go1_model())
    targets = fake.control({}, {"velocity_command": [0.5, 0.0, 0.0]})
    validate_targets(targets, go1_model())
    assert fake.control_calls == [({}, {"velocity_command": [0.5, 0.0, 0.0]})]


def test_fake_robot_rejects_a_bad_model():
    bad = RobotModel(**{**go1_model().__dict__, "sha256": "not-a-digest"})
    with pytest.raises(RobotSchemaError, match=r"robot_model\['sha256'\]"):
        FakeRobot(model=bad)


def test_fake_robot_rejects_a_bad_observation():
    with pytest.raises(RobotSchemaError, match="'velocity' was unexpected"):
        FakeRobot(observation=RobotObservation(time_s=0.0, values={"velocity": 0.5}))


def test_fake_robot_checks_the_observation_it_returns():
    fake = FakeRobot()
    fake.observe().values["velocity"] = 0.5  # values is a plain, mutable dict
    with pytest.raises(RobotSchemaError, match="'velocity' was unexpected"):
        fake.observe()


# --- numbers JSON cannot carry, and the error's key (Vera's Low on #27) ----------------------

HUGE = 10**400  # an int too large for a float


@pytest.mark.parametrize(
    ("call", "key"),
    [
        (
            lambda: validate_command({"velocity_command": [HUGE, 0, 0]}),
            "command['velocity_command'][0]",
        ),
        (
            lambda: validate_targets({**go1_targets(), "FR_hip": HUGE}, go1_model()),
            "control_targets['FR_hip']",
        ),
        (lambda: validate_observation_values({"tick": HUGE}), "observation_values['tick']"),
        (
            lambda: FakeRobot().control({}, {"velocity_command": [0, HUGE, 0]}),
            "command['velocity_command'][1]",
        ),
    ],
    ids=["command", "targets", "tick", "fake-robot"],
)
def test_an_int_too_large_for_a_float_is_a_schema_error_with_its_key(call, key):
    with pytest.raises(RobotSchemaError, match="is too large for a float") as caught:
        call()
    assert caught.value.key == key


def test_a_large_int_a_float_can_hold_still_passes():
    validate_command({"velocity_command": [10**300, 0, 0]})
    validate_observation_values({"tick": 10**300})


@pytest.mark.parametrize(
    ("call", "key"),
    [
        (lambda: validate_command({"gait": "walk"}), "command"),
        (
            lambda: validate_command({"velocity_command": [float("nan"), 0, 0]}),
            "command['velocity_command'][0]",
        ),
        (
            lambda: validate_targets({**go1_targets(), "FR_knee": 0.0}, go1_model()),
            "control_targets['FR_knee']",
        ),
        (lambda: validate_observation_values({"tick": -1}), "observation_values['tick']"),
    ],
    ids=["unknown-key", "nan", "unknown-actuator", "bad-value"],
)
def test_every_schema_error_carries_its_key(call, key):
    with pytest.raises(RobotSchemaError) as caught:
        call()
    assert caught.value.key == key


# --- finite control targets, in the schema and in validate_targets -------------------------

TARGETS_SCHEMA = Draft202012Validator(robot_schema("control-targets"))
DOUBLE_MAX = 1.7976931348623157e308


@pytest.mark.parametrize(
    "value",
    [float("inf"), float("-inf"), HUGE, -HUGE, json.loads("1e400"), json.loads("-1e400")],
    ids=["inf", "-inf", "huge-int", "-huge-int", "json-1e400", "json--1e400"],
)
def test_the_control_targets_schema_alone_refuses_what_a_double_cannot_hold(value):
    assert list(TARGETS_SCHEMA.iter_errors({"FR_hip": value}))


@pytest.mark.parametrize("value", [DOUBLE_MAX, -DOUBLE_MAX, 10**300, 0, -1.8])
def test_the_control_targets_schema_alone_accepts_every_finite_double(value):
    assert not list(TARGETS_SCHEMA.iter_errors({"FR_hip": value}))


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (float("nan"), "must be a finite number"),
        (float("inf"), "must be a finite number"),
        (float("-inf"), "must be a finite number"),
        (json.loads("NaN"), "must be a finite number"),
        (json.loads("Infinity"), "must be a finite number"),
        (json.loads("-1e400"), "must be a finite number"),
        (HUGE, "is too large for a float"),
        (-HUGE, "is too large for a float"),
    ],
    ids=["nan", "inf", "-inf", "json-NaN", "json-Infinity", "json--1e400", "huge", "-huge"],
)
@pytest.mark.parametrize(
    "model", [None, GO1_ACTUATORS, go1_model()], ids=["none", "names", "model"]
)
def test_validate_targets_refuses_a_non_finite_target_and_names_it(value, message, model):
    with pytest.raises(RobotSchemaError, match=message) as caught:
        validate_targets({**go1_targets(), "FR_hip": value}, model)
    assert caught.value.key == "control_targets['FR_hip']"
    assert isinstance(caught.value, ValueError)


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("dtype", ["float16", "float32", "float64", "longdouble"])
def test_finite_numpy_targets_pass_the_bounded_schema_without_a_warning(dtype):
    validate_targets({name: getattr(numpy, dtype)(0.1) for name in GO1_ACTUATORS}, go1_model())


# --- non-finite Decimal, refused like a non-finite float (Vera's L1 on livingproof-sim#36) ---

NON_FINITE_DECIMALS = [Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity")]
DECIMAL_IDS = ["NaN", "sNaN", "Infinity", "-Infinity"]
DECIMAL_PATHS = [
    (
        lambda d: validate_command({"velocity_command": [d, 0, 0]}),
        "command['velocity_command'][0]",
    ),
    (
        lambda d: validate_apply_inputs({"velocity_command": [0, d, 0]}),
        "apply_inputs['velocity_command'][1]",
    ),
    (
        lambda d: FakeRobot().control({}, {"velocity_command": [0, 0, d]}),
        "command['velocity_command'][2]",
    ),
    (
        lambda d: validate_targets({**go1_targets(), "FR_hip": d}),
        "control_targets['FR_hip']",
    ),
    (
        lambda d: validate_targets({**go1_targets(), "FR_hip": d}, go1_model()),
        "control_targets['FR_hip']",
    ),
    (
        lambda d: validate_observation_values({"actuator_targets": {"FR_hip": d}}),
        "observation_values['actuator_targets']['FR_hip']",
    ),
    (
        lambda d: validate_model({**go1_model().to_config(), "control_dt_s": d}),
        "robot_model['control_dt_s']",
    ),
]
DECIMAL_PATH_IDS = [
    "command",
    "apply-inputs",
    "fake-robot",
    "targets",
    "targets-model",
    "observation-targets",
    "model-dt",
]


@pytest.mark.parametrize(("call", "key"), DECIMAL_PATHS, ids=DECIMAL_PATH_IDS)
@pytest.mark.parametrize("value", NON_FINITE_DECIMALS, ids=DECIMAL_IDS)
def test_a_non_finite_decimal_is_a_schema_error_with_its_key(value, call, key):
    with pytest.raises(RobotSchemaError) as caught:
        call(value)
    assert caught.value.key == key


@pytest.mark.parametrize(
    ("value", "as_float"),
    list(zip(NON_FINITE_DECIMALS, [math.nan, math.nan, math.inf, -math.inf], strict=True)),
    ids=DECIMAL_IDS,
)
def test_a_non_finite_decimal_gets_the_same_key_as_a_non_finite_float(value, as_float):
    with pytest.raises(RobotSchemaError) as from_float:
        validate_command({"velocity_command": [as_float, 0, 0]})
    with pytest.raises(RobotSchemaError) as from_decimal:
        validate_command({"velocity_command": [value, 0, 0]})
    assert from_decimal.value.key == from_float.value.key


@pytest.mark.parametrize("value", [Decimal("1.5"), Decimal("-0"), Decimal("1E-400")])
def test_a_finite_decimal_passes_as_before(value):
    validate_command({"velocity_command": [value, 0, 0]})
    validate_apply_inputs({"velocity_command": [0, value, 0]})
    validate_targets({**go1_targets(), "FR_hip": value}, go1_model())
    validate_observation_values({"actuator_targets": {"FR_hip": value}})


def test_a_finite_decimal_too_large_for_a_double_is_still_refused_by_the_targets_bound():
    with pytest.raises(RobotSchemaError) as caught:
        validate_targets({**go1_targets(), "FR_hip": Decimal("1E+400")}, go1_model())
    assert caught.value.key == "control_targets['FR_hip']"


# --- complex numbers and Decimals too large for a float (Rivet's ruling, Vera's N2 on #32) ---

UNREAL_OR_TOO_LARGE = [
    complex("nan"),
    complex(1, 2),
    complex(1, 0),
    numpy.complex64(1),
    numpy.complex128(0.5),
    Decimal("1E+400"),
    Decimal("-1E+400"),
]
UNREAL_OR_TOO_LARGE_IDS = [
    "complex-nan",
    "complex",
    "complex-real-valued",
    "numpy-complex64",
    "numpy-complex128",
    "decimal-1E+400",
    "decimal--1E+400",
]
FAKE_ROBOT_APPLY = (
    lambda d: FakeRobot().apply({"velocity_command": [d, 0, 0]}),
    "apply_inputs['velocity_command'][0]",
)


@pytest.mark.parametrize(
    ("call", "key"),
    [*DECIMAL_PATHS, FAKE_ROBOT_APPLY],
    ids=[*DECIMAL_PATH_IDS, "fake-robot-apply"],
)
@pytest.mark.parametrize("value", UNREAL_OR_TOO_LARGE, ids=UNREAL_OR_TOO_LARGE_IDS)
def test_a_complex_or_a_decimal_too_large_for_a_float_is_a_schema_error_with_its_key(
    value, call, key
):
    with pytest.raises(RobotSchemaError) as caught:
        call(value)
    assert caught.value.key == key


@pytest.mark.parametrize(
    "value", [Decimal("1E+308"), Decimal("-1.7976931348623157E+308"), Decimal("1E-400")]
)
def test_a_decimal_a_float_can_hold_still_passes(value):
    FakeRobot().apply({"velocity_command": [value, 0, 0]})
    validate_command({"velocity_command": [value, 0, 0]})
    validate_targets({**go1_targets(), "FR_hip": value}, go1_model())
    validate_model({**go1_model().to_config(), "control_dt_s": abs(value)})


# --- the bad value a message shows is capped ---------------------------------------------


@pytest.mark.parametrize(
    ("call", "key", "shown"),
    [
        (
            lambda: validate_observation_values({"tick": -(10**300)}),
            "observation_values['tick']",
            "(302 chars) is less than the minimum of 0",
        ),
        (
            lambda: validate_command({"velocity_command": [0.0] * 1000}),
            "command['velocity_command']",
            "(5000 chars) is too long",
        ),
    ],
    ids=["long-int", "long-list"],
)
def test_a_schema_error_caps_the_bad_value_it_shows(call, key, shown):
    with pytest.raises(RobotSchemaError) as caught:
        call()
    assert caught.value.key == key
    assert shown in str(caught.value)
    assert len(str(caught.value)) < 200


def test_a_short_bad_value_is_shown_whole():
    with pytest.raises(RobotSchemaError, match=r"observation_values\['tick'\]: -1 is less than"):
        validate_observation_values({"tick": -1})


def test_a_capped_negative_int_keeps_its_minus_sign():
    with pytest.raises(RobotSchemaError) as caught:
        validate_observation_values({"tick": -(10**300)})
    assert caught.value.key == "observation_values['tick']"
    assert str(caught.value).startswith("observation_values['tick']: -1000")
    assert len(str(caught.value)) < 200


@pytest.mark.parametrize(
    ("value", "whole"),
    [(-(10**78), True), (-(10**79), False)],
    ids=["80-chars-whole", "81-chars-capped"],
)
def test_a_bad_value_is_capped_past_80_characters(value, whole):
    assert len(repr(value)) == (80 if whole else 81)
    with pytest.raises(RobotSchemaError) as caught:
        validate_observation_values({"tick": value})
    assert caught.value.key == "observation_values['tick']"
    assert (repr(value) in str(caught.value)) is whole
    assert str(caught.value).startswith("observation_values['tick']: -1")
