# SPDX-License-Identifier: Apache-2.0
"""The robot contract's JSON Schemas, shipped as package data, and their validate functions.

The schemas are the source of truth for the robot contract's data. They live under
``schema/`` in this package and are read through :mod:`importlib.resources`, so an
installed wheel carries them. ``jsonschema`` is imported only when a schema is used, so
``load_robot`` and the CLI do not pay for it. Each ``$id`` is this repository's identifier
(``https://github.com/Living-Proof-Labs/livingproof-robot/schema/<name>.schema.json``). It is a
name, not an address: nothing is fetched.

Another package references a schema by that ``$id`` and resolves it with :func:`schema_registry`
(or adds :func:`schema_resources` to its own registry). For example, the simulator setup
config's ``robot_model`` is::

    {"$ref": "https://github.com/Living-Proof-Labs/livingproof-robot/schema/robot-model.schema.json"}
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from functools import cache
from importlib import resources
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from referencing import Registry, Resource

    from livingproof_robot.contract import RobotModel, RobotObservation

SCHEMA_ROOT = resources.files("livingproof_robot") / "schema"
SCHEMA_BASE_ID = "https://github.com/Living-Proof-Labs/livingproof-robot/schema/"
NAMES = ("robot-model", "command", "control-targets", "apply-inputs", "observation-values")
ROBOT_MODEL_SCHEMA_ID = f"{SCHEMA_BASE_ID}robot-model.schema.json"
COMMAND_SCHEMA_ID = f"{SCHEMA_BASE_ID}command.schema.json"
CONTROL_TARGETS_SCHEMA_ID = f"{SCHEMA_BASE_ID}control-targets.schema.json"
APPLY_INPUTS_SCHEMA_ID = f"{SCHEMA_BASE_ID}apply-inputs.schema.json"
OBSERVATION_VALUES_SCHEMA_ID = f"{SCHEMA_BASE_ID}observation-values.schema.json"


class RobotSchemaError(ValueError):
    """A value does not match a robot contract schema. The message names the bad key or value."""


@cache
def _load(name: str) -> str:
    return SCHEMA_ROOT.joinpath(f"{name}.schema.json").read_text(encoding="utf-8")


def robot_schema(name: str) -> dict[str, Any]:
    """A fresh copy of the schema document called ``name`` (one of :data:`NAMES`)."""
    if name not in NAMES:
        raise ValueError(f"no robot schema named {name!r}; expected one of {NAMES}")
    return json.loads(_load(name))


def robot_schemas() -> dict[str, dict[str, Any]]:
    """Every robot schema, keyed by its ``$id``."""
    documents = (robot_schema(name) for name in NAMES)
    return {document["$id"]: document for document in documents}


def schema_resources() -> list[tuple[str, Resource]]:
    """``($id, resource)`` pairs for ``referencing.Registry().with_resources(...)``."""
    from referencing import Resource
    from referencing.jsonschema import DRAFT202012

    return [
        (schema_id, Resource.from_contents(document, default_specification=DRAFT202012))
        for schema_id, document in robot_schemas().items()
    ]


def schema_registry() -> Registry:
    """A ``referencing.Registry`` holding every robot schema, so a ``$ref`` to any of them resolves."""
    from referencing import Registry

    return Registry().with_resources(schema_resources())


def _where(label: str, path: Any) -> str:
    return label + "".join(f"[{part!r}]" for part in path)


def _plain(value: Any) -> Any:
    """The value as JSON data: mappings become dicts and tuples become lists."""
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _non_finite(value: Any, path: tuple = ()) -> tuple | None:
    """The path of the first NaN or infinite number, which JSON cannot carry, or None."""
    if isinstance(value, float) and not math.isfinite(value):
        return path
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, list):
        items = enumerate(value)
    else:
        return None
    for key, item in items:
        found = _non_finite(item, (*path, key))
        if found is not None:
            return found
    return None


def _check(schema: dict[str, Any], value: Any, label: str) -> None:
    from jsonschema import Draft202012Validator

    value = _plain(value)
    validator = Draft202012Validator(schema, registry=schema_registry())
    errors = sorted(
        validator.iter_errors(value),
        key=lambda error: [str(part) for part in error.absolute_path],
    )
    if errors:
        first = errors[0]
        raise RobotSchemaError(f"{_where(label, first.absolute_path)}: {first.message}")
    bad = _non_finite(value)
    if bad is not None:
        raise RobotSchemaError(f"{_where(label, bad)}: must be a finite number")


def _validate(name: str, value: Any, label: str) -> None:
    _check(robot_schema(name), value, label)


def validate_model(model: RobotModel | Mapping[str, Any]) -> None:
    """Check a ``RobotModel`` or its ``to_config()`` mapping against the robot model schema.

    Raises :class:`RobotSchemaError` naming the unknown key, the missing key or the bad value.
    """
    config = model.to_config() if hasattr(model, "to_config") else model
    if isinstance(config, Mapping):
        config = dict(config)
    _validate("robot-model", config, "robot_model")


def validate_command(command: Mapping[str, Any]) -> None:
    """Check a trial command (``control(sensors, command)``) against the command schema."""
    _validate("command", command, "command")


def validate_apply_inputs(inputs: Mapping[str, Any]) -> None:
    """Check ``Robot.apply(inputs)`` against the apply-inputs schema."""
    _validate("apply-inputs", inputs, "apply_inputs")


def _actuators(model: RobotModel | Mapping[str, Any] | Iterable[str]) -> list[str]:
    if hasattr(model, "actuators") and not isinstance(model, Mapping):
        return list(model.actuators)
    if isinstance(model, Mapping):
        validate_model(model)
        return list(model["actuators"])
    return list(model)


def validate_targets(
    targets: Mapping[str, Any],
    model: RobotModel | Mapping[str, Any] | Iterable[str] | None = None,
) -> None:
    """Check what ``control()`` returned against the control-targets schema.

    With ``model`` (a ``RobotModel``, its ``to_config()`` mapping, or the actuator names),
    a target for an actuator the model does not have is rejected and named.
    """
    if model is None:
        _validate("control-targets", targets, "control_targets")
        return
    schema = {
        "allOf": [{"$ref": CONTROL_TARGETS_SCHEMA_ID}],
        "propertyNames": {"enum": _actuators(model)},
    }
    try:
        _check(schema, targets, "control_targets")
    except RobotSchemaError as error:
        if "is not one of" in str(error):
            unknown = (
                sorted(set(targets) - set(_actuators(model)))
                if isinstance(targets, Mapping)
                else []
            )
            raise RobotSchemaError(
                f"control_targets: {', '.join(map(repr, unknown))} not among the model's actuators"
            ) from error
        raise


def validate_observation_values(observation: RobotObservation | Mapping[str, Any]) -> None:
    """Check a ``RobotObservation`` (or its ``values``) against the observation-values schema."""
    values = (
        observation.values
        if hasattr(observation, "values") and not isinstance(observation, Mapping)
        else observation
    )
    _validate("observation-values", values, "observation_values")
