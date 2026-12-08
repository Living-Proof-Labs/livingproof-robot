# SPDX-License-Identifier: Apache-2.0
"""Resolve an installed robot by name.

Providers register a zero-argument callable under the ``livingproof.robots``
entry-point group. Names follow the Living Proof plugin convention
(``[a-z][a-z0-9-]*``). Discovery reads distribution metadata and does not
import a provider until that name is selected.
"""

import re
from importlib.metadata import EntryPoint, entry_points

from livingproof_robot.contract import Robot

_GROUP = "livingproof.robots"
_NAME = re.compile(r"[a-z][a-z0-9-]*")


class RobotResolutionError(LookupError):
    """A robot name could not be resolved to a Robot."""


def available_robots() -> list[str]:
    """Return installed robot names, sorted, without importing providers."""
    return sorted(_providers())


def load_robot(name: str) -> Robot:
    """Return a new Robot from the installed provider for ``name``."""
    if not isinstance(name, str) or _NAME.fullmatch(name) is None:
        raise RobotResolutionError(
            f"Invalid robot name {name!r}. Names must match [a-z][a-z0-9-]*."
        )
    entries = _providers().get(name, [])
    if not entries:
        available = available_robots()
        listed = ", ".join(available) if available else "none installed"
        raise RobotResolutionError(f"Unknown robot {name!r}. Available robots: {listed}.")
    if len(entries) != 1:
        details = ", ".join(_provider_label(entry) for entry in _sorted_entries(entries))
        raise RobotResolutionError(f"Multiple distributions provide robot {name!r}: {details}.")
    entry = entries[0]
    try:
        factory = entry.load()
    except Exception as exc:
        raise RobotResolutionError(
            f"Cannot load robot {name!r}: {type(exc).__name__}: {exc}"
        ) from exc
    if not callable(factory):
        raise RobotResolutionError(f"Robot {name!r} provider {entry.value!r} is not callable.")
    try:
        robot = factory()
    except Exception as exc:
        raise RobotResolutionError(
            f"Cannot load robot {name!r}: {type(exc).__name__}: {exc}"
        ) from exc
    if not isinstance(robot, Robot):
        raise RobotResolutionError(
            f"Robot {name!r} provider {entry.value!r} did not return a Robot."
        )
    return robot


def _providers() -> dict[str, list[EntryPoint]]:
    found: dict[str, list[EntryPoint]] = {}
    for entry in entry_points(group=_GROUP):
        if _NAME.fullmatch(entry.name):
            found.setdefault(entry.name, []).append(entry)
    return found


def _sorted_entries(entries: list[EntryPoint]) -> list[EntryPoint]:
    return sorted(entries, key=lambda entry: (_dist_name(entry), entry.value))


def _dist_name(entry: EntryPoint) -> str:
    dist = entry.dist
    if dist is None or not dist.name:
        return "unknown"
    return dist.name


def _provider_label(entry: EntryPoint) -> str:
    return f"{_dist_name(entry)} ({entry.value})"
