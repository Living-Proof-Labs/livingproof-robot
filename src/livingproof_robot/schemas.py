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
from collections.abc import Mapping
from functools import cache
from importlib import resources
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from referencing import Registry, Resource

    from livingproof_robot.contract import RobotModel

SCHEMA_ROOT = resources.files("livingproof_robot") / "schema"
SCHEMA_BASE_ID = "https://github.com/Living-Proof-Labs/livingproof-robot/schema/"
NAMES = ("robot-model",)
ROBOT_MODEL_SCHEMA_ID = f"{SCHEMA_BASE_ID}robot-model.schema.json"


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


def _validate(name: str, value: Any, label: str) -> None:
    from jsonschema import Draft202012Validator

    validator = Draft202012Validator(robot_schema(name), registry=schema_registry())
    errors = sorted(validator.iter_errors(value), key=lambda error: list(error.absolute_path))
    if errors:
        first = errors[0]
        raise RobotSchemaError(f"{_where(label, first.absolute_path)}: {first.message}")


def validate_model(model: RobotModel | Mapping[str, Any]) -> None:
    """Check a ``RobotModel`` or its ``to_config()`` mapping against the robot model schema.

    Raises :class:`RobotSchemaError` naming the unknown key, the missing key or the bad value.
    """
    config = model.to_config() if hasattr(model, "to_config") else model
    if isinstance(config, Mapping):
        config = dict(config)
    _validate("robot-model", config, "robot_model")
