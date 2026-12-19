# SPDX-License-Identifier: Apache-2.0
"""Discover and validate packaged scenario verification configs for installed robots.

Robot adapter distributions register a zero-argument callable under the
``livingproof.robot_scenarios`` entry-point group, keyed by the robot name
(``[a-z][a-z0-9-]*``, matching ``livingproof.robots``). The callable returns a
directory (:class:`importlib.resources.abc.Traversable`, including
:class:`pathlib.Path`) containing one ``<scenario-id>.json`` file directly per
scenario. Scenario identifiers also match ``[a-z][a-z0-9-]*``.

This module reads distribution metadata for robot discovery without importing
providers, keeps legacy adapters without ``livingproof.robot_scenarios`` working
cleanly, and validates only the minimal envelope owned by the robot contract
(a finite JSON object with ``format``, object ``trial``, and an optional
``trial.scenario`` whose base name matches ``<scenario-id>``). Full
verification config validation belongs to the verifier.
"""

from __future__ import annotations

import json
import math
import re
import zipfile
import zlib
from collections.abc import Mapping
from importlib.metadata import EntryPoint, entry_points
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any, NoReturn

from livingproof_robot.registry import (
    _NAME,
    _provider_label,
    _sorted_entries,
)
from livingproof_robot.registry import (
    _providers as _robot_providers,
)

SCENARIO_CONFIGS_GROUP = "livingproof.robot_scenarios"
_BAD_TEXT_RE = re.compile(r"[\s\x00-\x1f\x7f]")
_VERSION_RE = re.compile(r"[^\s@\x00-\x1f\x7f]+")


class RobotScenarioConfigError(LookupError):
    """Raised when packaged scenario configs cannot be resolved, read, or validated.

    Subclasses :class:`LookupError` to match :class:`~livingproof_robot.RobotResolutionError`,
    and covers both missing/invalid entry points and malformed config content.
    """


def available_scenario_robots() -> list[str]:
    """Return installed robot names declaring packaged scenario configs, sorted."""
    return sorted(_scenario_providers())


def available_scenarios(robot: str) -> list[str]:
    """Return sorted scenario IDs packaged for ``robot``.

    Returns an empty list when ``robot`` is installed under ``livingproof.robots``
    but does not yet register a ``livingproof.robot_scenarios`` entry point.
    """
    entries = _select_scenario_entries(robot, require_provider=False)
    return sorted(entries)


def load_scenario_config(robot: str, scenario_id: str) -> dict[str, Any]:
    """Return a freshly parsed, validated copy of ``scenario_id`` for ``robot``."""
    _validate_scenario_id(scenario_id)
    entries = _select_scenario_entries(robot, require_provider=True)
    entry = entries.get(scenario_id)
    if entry is None:
        listed = ", ".join(sorted(entries)) if entries else "none packaged"
        raise RobotScenarioConfigError(
            f"Unknown scenario {scenario_id!r} for robot {robot!r}. Available scenarios: {listed}."
        )
    return _read_and_validate(robot, scenario_id, entry)


def load_scenario_configs(robot: str) -> dict[str, dict[str, Any]]:
    """Return all validated packaged scenario configs for ``robot``, keyed by scenario ID.

    Returns an empty dictionary when ``robot`` is installed under
    ``livingproof.robots`` but does not yet register ``livingproof.robot_scenarios``.
    """
    entries = _select_scenario_entries(robot, require_provider=False)
    return {
        scenario_id: _read_and_validate(robot, scenario_id, entries[scenario_id])
        for scenario_id in sorted(entries)
    }


def validate_scenario_config(scenario_id: str, config: Any) -> dict[str, Any]:
    """Validate the minimal packaged scenario config envelope for ``scenario_id``.

    Checks that ``config`` is a mapping of JSON-compatible values (string keys,
    finite numbers representable as IEEE 754 floats, no arbitrary objects) with:

    - ``format``: a non-empty string with no whitespace or control characters.
    - ``trial``: a JSON object (mapping).
    - ``trial["scenario"]`` (when present): ``<scenario-id>`` or
      ``<scenario-id>@<version>`` with a non-empty version containing no ``@``,
      whitespace, or control characters.

    Returns a deep copy using plain ``dict`` and ``list`` containers so caller
    mutations cannot affect the input object.
    """
    _validate_scenario_id(scenario_id)
    if not isinstance(config, Mapping):
        raise RobotScenarioConfigError(
            f"Scenario config {scenario_id!r} must be a JSON object, got {type(config).__name__}."
        )
    normalized = _copy_json_value(config, f"scenario[{scenario_id!r}]")
    fmt = normalized.get("format")
    if not isinstance(fmt, str) or not fmt or _BAD_TEXT_RE.search(fmt):
        raise RobotScenarioConfigError(
            f"Scenario config {scenario_id!r} must include a non-empty string 'format' "
            "with no whitespace or control characters."
        )
    trial = normalized.get("trial")
    if not isinstance(trial, dict):
        raise RobotScenarioConfigError(
            f"Scenario config {scenario_id!r} must include a JSON object 'trial'."
        )
    if "scenario" in trial:
        declared = trial["scenario"]
        if not isinstance(declared, str) or not declared or _BAD_TEXT_RE.search(declared):
            raise RobotScenarioConfigError(
                f"Scenario config {scenario_id!r} field 'trial.scenario' must be a non-empty "
                "string with no whitespace or control characters."
            )
        base, sep, version = declared.partition("@")
        if base != scenario_id or (sep and _VERSION_RE.fullmatch(version) is None):
            raise RobotScenarioConfigError(
                f"Scenario config {scenario_id!r} declares 'trial.scenario'={declared!r}, "
                f"which does not match {scenario_id!r} or '{scenario_id}@<version>'."
            )
    return normalized


def validate_scenario_configs(robot: str) -> dict[str, dict[str, Any]]:
    """Verify that ``robot`` exposes at least one valid packaged scenario config.

    Unlike :func:`available_scenarios` and :func:`load_scenario_configs`, this
    conformance helper requires ``robot`` to be registered under both
    ``livingproof.robots`` and ``livingproof.robot_scenarios`` with the exact
    same entry-point name, and to package at least one ``<scenario-id>.json``
    file. Returns the validated mapping keyed by scenario ID.
    """
    entries = _select_scenario_entries(robot, require_provider=True)
    installed_robots = _robot_providers()
    if robot not in installed_robots:
        listed = ", ".join(sorted(installed_robots)) if installed_robots else "none installed"
        raise RobotScenarioConfigError(
            f"Robot {robot!r} registers {SCENARIO_CONFIGS_GROUP!r} but is not registered under "
            f"'livingproof.robots'. Both entry-point groups must use the same robot name. "
            f"Installed robots: {listed}."
        )
    if not entries:
        raise RobotScenarioConfigError(
            f"Robot {robot!r} registers {SCENARIO_CONFIGS_GROUP!r} but packages no "
            "scenario config files (<scenario-id>.json)."
        )
    return {
        scenario_id: _read_and_validate(robot, scenario_id, entries[scenario_id])
        for scenario_id in sorted(entries)
    }


def _scenario_providers() -> dict[str, list[EntryPoint]]:
    found: dict[str, list[EntryPoint]] = {}
    for entry in entry_points(group=SCENARIO_CONFIGS_GROUP):
        if _NAME.fullmatch(entry.name):
            found.setdefault(entry.name, []).append(entry)
    return found


def _validate_robot_name(robot: str) -> None:
    if not isinstance(robot, str) or _NAME.fullmatch(robot) is None:
        raise RobotScenarioConfigError(
            f"Invalid robot name {robot!r}. Names must match [a-z][a-z0-9-]*."
        )


def _validate_scenario_id(scenario_id: str) -> None:
    if not isinstance(scenario_id, str) or _NAME.fullmatch(scenario_id) is None:
        raise RobotScenarioConfigError(
            f"Invalid scenario ID {scenario_id!r}. IDs must match [a-z][a-z0-9-]*."
        )


def _select_scenario_entries(robot: str, *, require_provider: bool) -> dict[str, Traversable]:
    _validate_robot_name(robot)
    providers = _scenario_providers()
    entries = providers.get(robot, [])
    if not entries:
        installed_robots = _robot_providers()
        if robot in installed_robots:
            if not require_provider:
                return {}
            with_configs = sorted(providers)
            listed = ", ".join(with_configs) if with_configs else "none installed"
            raise RobotScenarioConfigError(
                f"Robot {robot!r} does not register packaged scenario configs under "
                f"{SCENARIO_CONFIGS_GROUP!r}. Robots with packaged scenario configs: {listed}."
            )
        all_known = sorted(set(installed_robots) | set(providers))
        listed = ", ".join(all_known) if all_known else "none installed"
        raise RobotScenarioConfigError(f"Unknown robot {robot!r}. Available robots: {listed}.")
    if len(entries) != 1:
        details = ", ".join(_provider_label(entry) for entry in _sorted_entries(entries))
        raise RobotScenarioConfigError(
            f"Multiple distributions provide scenario configs for robot {robot!r}: {details}."
        )
    root = _load_root(robot, entries[0])
    return _collect_entries(robot, root)


def _load_root(robot: str, entry: EntryPoint) -> Traversable:
    try:
        factory = entry.load()
    except Exception as exc:
        raise RobotScenarioConfigError(
            f"Cannot load scenario configs for robot {robot!r}: {type(exc).__name__}: {exc}"
        ) from exc
    if not callable(factory):
        raise RobotScenarioConfigError(
            f"Scenario config provider {entry.value!r} for robot {robot!r} is not callable."
        )
    try:
        root = factory()
    except Exception as exc:
        raise RobotScenarioConfigError(
            f"Cannot load scenario configs for robot {robot!r}: {type(exc).__name__}: {exc}"
        ) from exc
    if not isinstance(root, Traversable):
        raise RobotScenarioConfigError(
            f"Scenario config provider {entry.value!r} for robot {robot!r} must return a "
            f"Traversable directory (such as pathlib.Path or importlib.resources.files(...)), "
            f"got {type(root).__name__}."
        )
    try:
        is_dir = root.is_dir()
    except (OSError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
        raise RobotScenarioConfigError(
            f"Cannot inspect scenario config directory for robot {robot!r}: {exc}"
        ) from exc
    if not is_dir:
        raise RobotScenarioConfigError(
            f"Scenario config directory for robot {robot!r} does not exist or is not a directory."
        )
    return root


def _collect_entries(robot: str, root: Traversable) -> dict[str, Traversable]:
    root_resolved = root.resolve() if isinstance(root, Path) else None
    try:
        children = list(root.iterdir())
    except (OSError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
        raise RobotScenarioConfigError(
            f"Cannot list scenario configs for robot {robot!r}: {exc}"
        ) from exc
    found: dict[str, Traversable] = {}
    for entry in children:
        name = entry.name
        if not name or "/" in name or "\\" in name or "\x00" in name or name in (".", ".."):
            raise RobotScenarioConfigError(
                f"Invalid entry {name!r} in scenario configs for robot {robot!r}."
            )
        if not name.endswith(".json"):
            continue
        if isinstance(entry, Path):
            if entry.is_symlink():
                raise RobotScenarioConfigError(
                    f"Scenario config {name!r} for robot {robot!r} must not be a symlink."
                )
            resolved = entry.resolve()
            if root_resolved is not None:
                if not resolved.is_relative_to(root_resolved) or resolved == root_resolved:
                    raise RobotScenarioConfigError(
                        f"Scenario config {name!r} for robot {robot!r} escapes "
                        "the scenario directory."
                    )
            elif resolved.parent != entry.parent.resolve():
                raise RobotScenarioConfigError(
                    f"Scenario config {name!r} for robot {robot!r} escapes the scenario directory."
                )
        try:
            is_file = entry.is_file()
        except (OSError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
            raise RobotScenarioConfigError(
                f"Cannot inspect scenario config {name!r} for robot {robot!r}: {exc}"
            ) from exc
        if not is_file:
            raise RobotScenarioConfigError(
                f"Scenario config {name!r} for robot {robot!r} must be a regular file."
            )
        scenario_id = name.removesuffix(".json")
        if _NAME.fullmatch(scenario_id) is None:
            raise RobotScenarioConfigError(
                f"Invalid scenario config filename {name!r} for robot {robot!r}. "
                "Filenames must match [a-z][a-z0-9-]*.json."
            )
        if scenario_id in found:
            raise RobotScenarioConfigError(
                f"Duplicate scenario config {scenario_id!r} for robot {robot!r}."
            )
        found[scenario_id] = entry
    return found


def _copy_json_value(value: Any, path: str) -> Any:
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, (int, float)):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            raise RobotScenarioConfigError(
                f"{path}: number is too large for an IEEE 754 float."
            ) from None
        if not finite:
            raise RobotScenarioConfigError(f"{path}: number must be finite.")
        return value
    if isinstance(value, Mapping):
        copied: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise RobotScenarioConfigError(
                    f"{path}: object keys must be strings, got {type(key).__name__}."
                )
            copied[key] = _copy_json_value(item, f"{path}[{key!r}]")
        return copied
    if isinstance(value, list):
        return [_copy_json_value(item, f"{path}[{index}]") for index, item in enumerate(value)]
    raise RobotScenarioConfigError(
        f"{path}: value must be JSON-compatible, got {type(value).__name__}."
    )


def _reject_constant(value: str) -> NoReturn:
    raise ValueError(f"Non-finite JSON constant {value!r} is not allowed.")


def _parse_finite_float(raw: str) -> float:
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite JSON number {raw!r} is not allowed.")
    return value


def _load_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def _read_and_validate(robot: str, scenario_id: str, entry: Traversable) -> dict[str, Any]:
    try:
        raw = entry.read_text(encoding="utf-8")
    except (
        OSError,
        UnicodeDecodeError,
        zipfile.BadZipFile,
        EOFError,
        zlib.error,
        RuntimeError,
    ) as exc:
        raise RobotScenarioConfigError(
            f"Cannot read scenario config {scenario_id!r} for robot {robot!r}: {exc}"
        ) from exc
    try:
        data = json.loads(
            raw,
            parse_float=_parse_finite_float,
            parse_constant=_reject_constant,
            object_pairs_hook=_load_json_object,
        )
    except ValueError as exc:
        raise RobotScenarioConfigError(
            f"Invalid JSON in scenario config {scenario_id!r} for robot {robot!r}: {exc}"
        ) from exc
    try:
        return validate_scenario_config(scenario_id, data)
    except RobotScenarioConfigError as exc:
        raise RobotScenarioConfigError(f"Robot {robot!r}: {exc}") from exc
