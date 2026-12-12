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
import numbers
from collections.abc import Iterable, Mapping
from decimal import Decimal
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
    """A value does not match a robot contract schema. The message names the bad key or value.

    ``key`` is where the problem is, for example ``command['velocity_command'][0]``.
    """

    def __init__(self, message: str, key: str | None = None) -> None:
        super().__init__(message)
        self.key = key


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
    """The value as JSON data: mappings become dicts, tuples lists, numpy floats floats."""
    # A finite numpy float16/float32/longdouble becomes a float, so a schema's number bounds
    # compare it as a double (numpy would cast the bound down and warn of overflow).
    # bool and int are left alone; a non-finite value is left for _bad_number to name.
    if (
        isinstance(value, numbers.Real)
        and not isinstance(value, (int, float))
        and math.isfinite(value)
    ):
        return float(value)
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _bad_number(value: Any, path: tuple = ()) -> tuple[tuple, str] | None:
    """The path of the first number JSON cannot carry as a double, and why, or None.

    NaN and infinity are refused, as a float or a ``decimal.Decimal``, and so is a number too
    large for a float (for example the int 10**400 or ``Decimal("1E+400")``). A complex number
    (``complex`` or a numpy complex scalar) is refused too: every number here is a real number.
    """
    # Decimal is not a numbers.Real, but jsonschema takes it as a number. is_finite() never
    # raises, not even for sNaN, which a comparison would (InvalidOperation).
    if isinstance(value, Decimal):
        if not value.is_finite():
            return path, "must be a finite number"
        # float() of a finite Decimal never raises: one too large for a float becomes +-inf.
        return None if math.isfinite(float(value)) else (path, "is too large for a float")
    # complex is a numbers.Number, which jsonschema also takes as a number, but not a Real.
    if isinstance(value, numbers.Complex) and not isinstance(value, numbers.Real):
        return path, "must be a real number"
    # numbers.Real covers int, float and every numpy floating scalar (float16/32/64), which
    # jsonschema also accepts as a number; bool is a Real but never non-finite.
    if isinstance(value, numbers.Real):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            return path, "is too large for a float"
        return None if finite else (path, "must be a finite number")
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, list):
        items = enumerate(value)
    else:
        return None
    for key, item in items:
        found = _bad_number(item, (*path, key))
        if found is not None:
            return found
    return None


_SHOWN_CHARS = 80


def _shown(value: Any) -> str:
    """The bad value as a message shows it: whole up to 80 characters, else its start and length.

    The start keeps a negative int's minus sign. An int that gets this far is one a float can
    hold (``_bad_number`` refused larger ones), so its repr is at most 310 characters.
    """
    text = repr(value)
    if len(text) > _SHOWN_CHARS:
        return f"{text[: _SHOWN_CHARS - 20]}... ({len(text)} chars)"
    return text


def _capped(error: Any) -> str:
    """The schema error's message with the bad value capped, so 10**300 is not 301 digits."""
    full = repr(error.instance)
    shown = _shown(error.instance)
    return error.message if shown == full else error.message.replace(full, shown)


@cache
def _validator(name: str) -> Any:
    """A validator for the named schema, built once."""
    from jsonschema import Draft202012Validator

    return Draft202012Validator(robot_schema(name), registry=schema_registry())


def _check(validator: Any, value: Any, label: str) -> None:
    value = _plain(value)
    # Numbers first, so NaN, infinity and a number too large for a float get the same message
    # whether or not a schema also bounds them (control-targets does, as far as JSON Schema can).
    bad = _bad_number(value)
    if bad is not None:
        where = _where(label, bad[0])
        raise RobotSchemaError(f"{where}: {bad[1]}", key=where)
    errors = sorted(
        validator.iter_errors(value),
        key=lambda error: [str(part) for part in error.absolute_path],
    )
    if errors:
        first = errors[0]
        where = _where(label, first.absolute_path)
        raise RobotSchemaError(f"{where}: {_capped(first)}", key=where)


def _validate(name: str, value: Any, label: str) -> None:
    _check(_validator(name), value, label)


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

    Every target must be a finite real number a float can hold: NaN, +inf, -inf (as a float or a
    ``decimal.Decimal``), a number too large for a float (such as ``10**400`` or
    ``Decimal("1E+400")``) and a complex number raise :class:`RobotSchemaError` whose ``key`` names
    the target, with or without ``model``. Python's ``json`` reads ``NaN``, ``Infinity`` and
    ``1e400``, and the schema cannot refuse NaN, so this check is what guarantees it.

    With ``model`` (a ``RobotModel``, its ``to_config()`` mapping, or the actuator names),
    a target for an actuator the model does not have is rejected and named.
    """
    _validate("control-targets", targets, "control_targets")
    if model is None:
        return
    unknown = sorted(set(targets) - set(_actuators(model)))
    if unknown:
        raise RobotSchemaError(
            f"control_targets: {', '.join(map(repr, unknown))} not among the model's actuators",
            key=_where("control_targets", unknown[:1]),
        )


def validate_observation_values(observation: RobotObservation | Mapping[str, Any]) -> None:
    """Check a ``RobotObservation`` (or its ``values``) against the observation-values schema."""
    values = (
        observation.values
        if hasattr(observation, "values") and not isinstance(observation, Mapping)
        else observation
    )
    _validate("observation-values", values, "observation_values")
