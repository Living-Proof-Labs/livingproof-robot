# SPDX-License-Identifier: Apache-2.0
"""Tests for packaged robot scenario verification config discovery and validation (#49)."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
import zipimport
from collections.abc import Iterator
from importlib.resources import files
from importlib.resources.readers import MultiplexedPath
from pathlib import Path
from typing import Any

import pytest

import livingproof_robot
from livingproof_robot import (
    SCENARIO_CONFIGS_GROUP,
    RobotScenarioConfigError,
    available_scenario_robots,
    available_scenarios,
    load_scenario_config,
    load_scenario_configs,
    validate_scenario_config,
    validate_scenario_configs,
)


@pytest.fixture(autouse=True)
def _isolate_dynamic_modules() -> Iterator[None]:
    """Remove dynamically imported test provider modules and zip caches after each test."""
    before_modules = set(sys.modules)
    before_zips = set(zipimport._zip_directory_cache)  # type: ignore[attr-defined]
    yield
    for name in set(sys.modules) - before_modules:
        sys.modules.pop(name, None)
    for key in set(zipimport._zip_directory_cache) - before_zips:  # type: ignore[attr-defined]
        zipimport._zip_directory_cache.pop(key, None)  # type: ignore[attr-defined]


def _write_dist(
    root: Path,
    dist_name: str,
    entry_points: str,
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    folder = root / f"{dist_name.replace('-', '_')}-1.0.dist-info"
    folder.mkdir()
    folder.joinpath("METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {dist_name}\nVersion: 1.0\n",
        encoding="utf-8",
    )
    folder.joinpath("entry_points.txt").write_text(entry_points, encoding="utf-8")


def _sample_config(scenario: str = "walk-hallway@0.2.0", **extra_trial: Any) -> dict[str, Any]:
    return {
        "format": "livingproof-verifier-config/2.0.0",
        "trial": {
            "configuration": "playground",
            "scenario": scenario,
            "world": {"id": "hallway-open", "version": "0.2.0"},
            **extra_trial,
        },
        "evaluators": [{"package": "example-evaluator", "version": "1.0.0"}],
    }


def _write_provider(
    tmp_path: Path,
    dist_name: str,
    module_name: str,
    robot_name: str,
    scenarios: dict[str, dict[str, Any]],
    *,
    register_robot: bool = True,
    subdir: str = "_runtime_data/scenarios",
    extra_files: dict[str, str] | None = None,
) -> Path:
    site = tmp_path / dist_name
    pkg = site / module_name
    scenarios_dir = pkg / subdir
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "scenarios.py").write_text(
        "from importlib import resources\n\n"
        "def scenario_configs_dir():\n"
        f"    return resources.files({module_name!r}) / {subdir!r}\n",
        encoding="utf-8",
    )
    for scenario_id, payload in scenarios.items():
        (scenarios_dir / f"{scenario_id}.json").write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )
    for name, content in (extra_files or {}).items():
        (scenarios_dir / name).write_text(content, encoding="utf-8")
    ep_lines = [
        f"[{SCENARIO_CONFIGS_GROUP}]",
        f"{robot_name} = {module_name}.scenarios:scenario_configs_dir",
    ]
    if register_robot:
        ep_lines += [
            "[livingproof.robots]",
            f"{robot_name} = livingproof_robot.contract:FakeRobot",
        ]
    _write_dist(site, dist_name, "\n".join(ep_lines) + "\n")
    return scenarios_dir


def test_scenario_exports() -> None:
    expected = (
        "SCENARIO_CONFIGS_GROUP",
        "RobotScenarioConfigError",
        "available_scenario_robots",
        "available_scenarios",
        "load_scenario_config",
        "load_scenario_configs",
        "validate_scenario_config",
        "validate_scenario_configs",
    )
    for name in expected:
        assert name in livingproof_robot.__all__
        assert hasattr(livingproof_robot, name)
    assert SCENARIO_CONFIGS_GROUP == "livingproof.robot_scenarios"
    assert issubclass(RobotScenarioConfigError, LookupError)


def test_legacy_robot_without_scenario_entry_point_is_backwards_compatible(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    site = tmp_path / "legacy"
    _write_dist(site, "legacy-robot", "[livingproof.robots]\nlegacy = missing:build\n")
    monkeypatch.setattr(sys, "path", [str(site)])

    assert available_scenario_robots() == []
    assert available_scenarios("legacy") == []
    assert load_scenario_configs("legacy") == {}
    with pytest.raises(RobotScenarioConfigError, match=SCENARIO_CONFIGS_GROUP):
        load_scenario_config("legacy", "walk-hallway")
    with pytest.raises(RobotScenarioConfigError, match=SCENARIO_CONFIGS_GROUP):
        validate_scenario_configs("legacy")


def test_discover_load_and_validate_multiple_robots(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_provider(
        tmp_path,
        "alpha-pkg",
        "alpha_pkg",
        "alpha",
        {
            "walk-corner-left": _sample_config("walk-corner-left@0.3.0", duration_s=27),
            "walk-hallway": _sample_config("walk-hallway@0.2.0"),
        },
        subdir="_runtime_data/scenarios",
        extra_files={"README.md": "ignored\n", "UPPER.JSON": "ignored\n"},
    )
    _write_provider(
        tmp_path,
        "beta-pkg",
        "beta_pkg",
        "beta",
        {"walk-hallway": _sample_config("walk-hallway@0.2.0", duration_s=27)},
        subdir="_data/scenarios",
    )
    # Invalid entry-point name is skipped by metadata discovery.
    _write_dist(
        tmp_path / "bad-ep",
        "bad-ep",
        f"[{SCENARIO_CONFIGS_GROUP}]\nBad = bad_pkg:missing\n",
    )
    monkeypatch.setattr(
        sys,
        "path",
        [str(tmp_path / "alpha-pkg"), str(tmp_path / "beta-pkg"), str(tmp_path / "bad-ep")],
    )

    assert available_scenario_robots() == ["alpha", "beta"]
    assert available_scenarios("alpha") == ["walk-corner-left", "walk-hallway"]
    assert available_scenarios("beta") == ["walk-hallway"]

    loaded = load_scenario_config("alpha", "walk-corner-left")
    assert loaded["trial"]["duration_s"] == 27
    # Returning a freshly parsed copy keeps repeated loads independent.
    loaded["trial"]["duration_s"] = 999
    assert load_scenario_config("alpha", "walk-corner-left")["trial"]["duration_s"] == 27

    all_alpha = load_scenario_configs("alpha")
    assert list(all_alpha) == ["walk-corner-left", "walk-hallway"]
    assert validate_scenario_configs("beta") == {
        "walk-hallway": _sample_config("walk-hallway@0.2.0", duration_s=27)
    }


def test_single_distribution_can_expose_multiple_robots(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    site = tmp_path / "vendor"
    pkg = site / "vendor_robots"
    for robot in ("g1", "go1"):
        folder = pkg / "scenarios" / robot
        folder.mkdir(parents=True)
        (folder / "walk-hallway.json").write_text(
            json.dumps(_sample_config("walk-hallway@0.2.0", robot_tag=robot)),
            encoding="utf-8",
        )
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "scenarios.py").write_text(
        "from importlib import resources\n"
        "def g1_dir():\n"
        "    return resources.files('vendor_robots') / 'scenarios' / 'g1'\n"
        "def go1_dir():\n"
        "    return resources.files('vendor_robots') / 'scenarios' / 'go1'\n",
        encoding="utf-8",
    )
    _write_dist(
        site,
        "vendor-robots",
        f"[{SCENARIO_CONFIGS_GROUP}]\n"
        "g1 = vendor_robots.scenarios:g1_dir\n"
        "go1 = vendor_robots.scenarios:go1_dir\n"
        "[livingproof.robots]\n"
        "g1 = livingproof_robot.contract:FakeRobot\n"
        "go1 = livingproof_robot.contract:FakeRobot\n",
    )
    monkeypatch.setattr(sys, "path", [str(site)])

    assert available_scenario_robots() == ["g1", "go1"]
    assert load_scenario_config("g1", "walk-hallway")["trial"]["robot_tag"] == "g1"
    assert load_scenario_config("go1", "walk-hallway")["trial"]["robot_tag"] == "go1"
    assert "walk-hallway" in validate_scenario_configs("g1")


def test_zip_wheel_traversable_works(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    wheel = tmp_path / "zip_robot-1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as zf:
        zf.writestr("zip_robot/__init__.py", "")
        zf.writestr(
            "zip_robot/scenarios.py",
            "from importlib import resources\n"
            "def scenario_dir():\n"
            "    return resources.files('zip_robot') / '_data' / 'scenarios'\n",
        )
        zf.writestr(
            "zip_robot/_data/scenarios/walk-hallway.json",
            json.dumps(_sample_config("walk-hallway@0.2.0", duration_s=15)),
        )
        zf.writestr(
            "zip_robot-1.0.dist-info/METADATA",
            "Metadata-Version: 2.1\nName: zip-robot\nVersion: 1.0\n",
        )
        zf.writestr(
            "zip_robot-1.0.dist-info/entry_points.txt",
            f"[{SCENARIO_CONFIGS_GROUP}]\n"
            "zipped = zip_robot.scenarios:scenario_dir\n"
            "[livingproof.robots]\n"
            "zipped = livingproof_robot.contract:FakeRobot\n",
        )
    monkeypatch.setattr(sys, "path", [str(wheel)])

    assert available_scenario_robots() == ["zipped"]
    assert available_scenarios("zipped") == ["walk-hallway"]
    assert load_scenario_config("zipped", "walk-hallway")["trial"]["duration_s"] == 15
    assert "walk-hallway" in validate_scenario_configs("zipped")
    assert not isinstance(files("zip_robot") / "_data" / "scenarios", Path)


@pytest.mark.filterwarnings("ignore:Duplicate name:UserWarning")
def test_duplicate_zip_entry_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    wheel = tmp_path / "dup_zip-1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as zf:
        zf.writestr("dup_zip/__init__.py", "")
        zf.writestr(
            "dup_zip/scenarios.py",
            "from importlib import resources\n"
            "def scenario_dir():\n"
            "    return resources.files('dup_zip') / '_data' / 'scenarios'\n",
        )
        zf.writestr("dup_zip/_data/scenarios/walk-hallway.json", json.dumps(_sample_config()))
        zf.writestr("dup_zip/_data/scenarios/walk-hallway.json", json.dumps(_sample_config()))
        zf.writestr(
            "dup_zip-1.0.dist-info/METADATA",
            "Metadata-Version: 2.1\nName: dup-zip\nVersion: 1.0\n",
        )
        zf.writestr(
            "dup_zip-1.0.dist-info/entry_points.txt",
            f"[{SCENARIO_CONFIGS_GROUP}]\ndupzip = dup_zip.scenarios:scenario_dir\n",
        )
    monkeypatch.setattr(sys, "path", [str(wheel)])

    with pytest.raises(RobotScenarioConfigError, match="Duplicate scenario config"):
        available_scenarios("dupzip")


def test_corrupt_zip_entry_wrapped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    wheel = tmp_path / "corrupt_zip-1.0-py3-none-any.whl"
    entry_name = "corrupt_zip/_data/scenarios/walk-hallway.json"
    with zipfile.ZipFile(wheel, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("corrupt_zip/__init__.py", "")
        zf.writestr(
            "corrupt_zip/scenarios.py",
            "from importlib import resources\n"
            "def scenario_dir():\n"
            "    return resources.files('corrupt_zip') / '_data' / 'scenarios'\n",
        )
        zf.writestr(entry_name, json.dumps(_sample_config()))
        zf.writestr(
            "corrupt_zip-1.0.dist-info/METADATA",
            "Metadata-Version: 2.1\nName: corrupt-zip\nVersion: 1.0\n",
        )
        zf.writestr(
            "corrupt_zip-1.0.dist-info/entry_points.txt",
            f"[{SCENARIO_CONFIGS_GROUP}]\ncorruptzip = corrupt_zip.scenarios:scenario_dir\n",
        )
    # Flip a byte inside the stored JSON payload so the archive directory stays valid
    # while reading the scenario entry raises zipfile.BadZipFile (CRC mismatch).
    with zipfile.ZipFile(wheel, "r") as zf:
        info = zf.getinfo(entry_name)
        payload_offset = info.header_offset + 30 + len(info.filename.encode("utf-8"))
    raw = bytearray(wheel.read_bytes())
    raw[payload_offset] ^= 0xFF
    wheel.write_bytes(raw)
    monkeypatch.setattr(sys, "path", [str(wheel)])

    assert available_scenarios("corruptzip") == ["walk-hallway"]
    with pytest.raises(RobotScenarioConfigError, match="Cannot read scenario config"):
        load_scenario_config("corruptzip", "walk-hallway")


def test_multiplexed_path_symlink_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    p1 = tmp_path / "ns1"
    p2 = tmp_path / "ns2"
    p1.mkdir()
    p2.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps(_sample_config()), encoding="utf-8")
    (p1 / "walk-hallway.json").symlink_to(outside)

    mp = MultiplexedPath(p1, p2)
    assert not isinstance(mp, Path)

    site = tmp_path / "mp-site"
    site.mkdir()
    (site / "mp_mod.py").write_text(
        f"from importlib.resources.readers import MultiplexedPath\n"
        f"from pathlib import Path\n"
        f"def scenario_dir():\n"
        f"    return MultiplexedPath(Path({str(p1)!r}), Path({str(p2)!r}))\n",
        encoding="utf-8",
    )
    _write_dist(
        site,
        "mp-robot",
        f"[{SCENARIO_CONFIGS_GROUP}]\nmprobot = mp_mod:scenario_dir\n",
    )
    monkeypatch.setattr(sys, "path", [str(site)])

    with pytest.raises(RobotScenarioConfigError, match="symlink"):
        available_scenarios("mprobot")


def test_unknown_robot_lists_installed_robots(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    site = tmp_path / "installed"
    _write_provider(tmp_path, "installed", "inst_pkg", "zeta", {"walk-hallway": _sample_config()})
    _write_dist(site / "other", "other-robot", "[livingproof.robots]\nalpha = missing:build\n")
    monkeypatch.setattr(sys, "path", [str(site), str(site / "other")])

    with pytest.raises(RobotScenarioConfigError, match="alpha, zeta"):
        available_scenarios("missing")
    with pytest.raises(RobotScenarioConfigError, match="alpha, zeta"):
        validate_scenario_configs("missing")


def test_unknown_robot_when_none_installed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_dist(tmp_path, "empty-dist", "")
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    with pytest.raises(RobotScenarioConfigError, match="none installed"):
        available_scenarios("missing")


def test_conformance_requires_matching_robot_entry_point(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_provider(
        tmp_path,
        "mismatch-pkg",
        "mismatch_pkg",
        "unitree-g1",
        {"walk-hallway": _sample_config()},
        register_robot=False,
    )
    _write_dist(
        tmp_path / "robot-only",
        "robot-only",
        "[livingproof.robots]\ng1 = missing:build\n",
    )
    monkeypatch.setattr(sys, "path", [str(tmp_path / "mismatch-pkg"), str(tmp_path / "robot-only")])

    # Consumers can still read it directly, but conformance rejects mismatched names.
    assert available_scenarios("unitree-g1") == ["walk-hallway"]
    with pytest.raises(RobotScenarioConfigError, match="livingproof.robots"):
        validate_scenario_configs("unitree-g1")


@pytest.mark.parametrize(
    "bad_name", ["G1", "bad_name", "9bot", "-bot", "", "walk-hallway\n", None, 123]
)
def test_invalid_robot_and_scenario_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, bad_name: Any
) -> None:
    site = tmp_path / "valid-robot"
    _write_dist(site, "valid-robot", "[livingproof.robots]\nvalid = missing:build\n")
    monkeypatch.setattr(sys, "path", [str(site)])

    with pytest.raises(RobotScenarioConfigError, match="Invalid robot name"):
        available_scenarios(bad_name)
    with pytest.raises(RobotScenarioConfigError, match="Invalid scenario ID"):
        load_scenario_config("valid", bad_name)
    with pytest.raises(RobotScenarioConfigError, match="Invalid scenario ID"):
        validate_scenario_config(bad_name, _sample_config())


def test_missing_scenario_lists_available(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_provider(
        tmp_path,
        "demo",
        "demo_pkg",
        "demo",
        {
            "walk-corner-left": _sample_config("walk-corner-left@0.3.0"),
            "walk-hallway": _sample_config("walk-hallway@0.2.0"),
        },
    )
    monkeypatch.setattr(sys, "path", [str(tmp_path / "demo")])
    with pytest.raises(RobotScenarioConfigError, match="walk-corner-left, walk-hallway"):
        load_scenario_config("demo", "walk-stairs")


def test_duplicate_providers_fail(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_provider(tmp_path, "prov-a", "prov_a", "dup", {"walk-hallway": _sample_config()})
    _write_provider(tmp_path, "prov-b", "prov_b", "dup", {"walk-hallway": _sample_config()})
    monkeypatch.setattr(sys, "path", [str(tmp_path / "prov-a"), str(tmp_path / "prov-b")])

    with pytest.raises(RobotScenarioConfigError, match=r"prov-a.*prov-b"):
        available_scenarios("dup")


def test_empty_scenario_directory_fails_conformance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_provider(tmp_path, "empty-scn", "empty_scn", "empty", {})
    monkeypatch.setattr(sys, "path", [str(tmp_path / "empty-scn")])

    assert available_scenarios("empty") == []
    with pytest.raises(RobotScenarioConfigError, match="no scenario config files"):
        validate_scenario_configs("empty")
    with pytest.raises(RobotScenarioConfigError, match="none packaged"):
        load_scenario_config("empty", "walk-hallway")


@pytest.mark.parametrize(
    ("case", "code_template", "match"),
    [
        ("noncall", "VALUE = 1\n", "not callable"),
        ("nontrav", "def bad():\n    return 'not/a/dir'\n", "Traversable"),
        (
            "missingdir",
            "from pathlib import Path\ndef bad():\n    return Path({missing!r})\n",
            "does not exist",
        ),
        ("raises", "def bad():\n    raise RuntimeError('boom')\n", "RuntimeError: boom"),
        (
            "iteroserror",
            (
                "class BadDir:\n"
                "    def is_dir(self):\n"
                "        return True\n"
                "    def iterdir(self):\n"
                "        raise PermissionError('denied')\n"
                "from importlib.resources.abc import Traversable\n"
                "class FakeTrav(BadDir):\n"
                "    def joinpath(self, *d): return self\n"
                "    def __truediv__(self, c): return self\n"
                "    def open(self, mode='r', *a, **k): raise OSError('denied')\n"
                "    def read_bytes(self): raise OSError('denied')\n"
                "    def read_text(self, encoding=None): raise OSError('denied')\n"
                "    def is_file(self): return False\n"
                "    @property\n"
                "    def name(self): return 'bad'\n"
                "def bad():\n"
                "    return FakeTrav()\n"
            ),
            "Cannot list scenario configs",
        ),
    ],
)
def test_bad_provider_errors_are_wrapped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, case: str, code_template: str, match: str
) -> None:
    site = tmp_path / f"bad-prov-{case}"
    site.mkdir()
    mod_name = f"bad_prov_{case}"
    code = code_template.format(missing=str(tmp_path / "nonexistent"))
    (site / f"{mod_name}.py").write_text(code, encoding="utf-8")
    attr = "VALUE" if "VALUE" in code else "bad"
    _write_dist(site, f"bad-prov-{case}", f"[{SCENARIO_CONFIGS_GROUP}]\nbad = {mod_name}:{attr}\n")
    monkeypatch.setattr(sys, "path", [str(site)])

    with pytest.raises(RobotScenarioConfigError, match=match):
        available_scenarios("bad")


def test_invalid_import_is_wrapped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_dist(
        tmp_path,
        "broken-import",
        f"[{SCENARIO_CONFIGS_GROUP}]\nbroken = nonexistent_scenario_mod:get_dir\n",
    )
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    with pytest.raises(RobotScenarioConfigError, match="ModuleNotFoundError"):
        available_scenarios("broken")


def test_invalid_json_filename_and_subdirectory_with_json_suffix_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_provider(
        tmp_path,
        "bad-file",
        "bad_file_pkg",
        "badfile",
        {},
        extra_files={"walk_hallway.json": json.dumps(_sample_config())},
    )
    monkeypatch.setattr(sys, "path", [str(tmp_path / "bad-file")])
    with pytest.raises(RobotScenarioConfigError, match="walk_hallway.json"):
        available_scenarios("badfile")

    scn_dir = _write_provider(tmp_path, "dir-json", "dir_json_pkg", "dirjson", {})
    (scn_dir / "walk-hallway.json").mkdir()
    monkeypatch.setattr(sys, "path", [str(tmp_path / "dir-json")])
    with pytest.raises(RobotScenarioConfigError, match="regular file"):
        available_scenarios("dirjson")


def test_symlink_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps(_sample_config()), encoding="utf-8")
    scn_dir = _write_provider(tmp_path, "sym-pkg", "sym_pkg", "sym", {})
    (scn_dir / "walk-hallway.json").symlink_to(outside)
    monkeypatch.setattr(sys, "path", [str(tmp_path / "sym-pkg")])

    with pytest.raises(RobotScenarioConfigError, match="symlink"):
        available_scenarios("sym")


def test_traversal_entry_name_rejected_via_entry_point(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    site = tmp_path / "trav"
    site.mkdir()
    (site / "trav_mod.py").write_text(
        "class FakeEntry:\n"
        "    name = '../escape.json'\n"
        "    def is_file(self): return True\n"
        "class FakeDir:\n"
        "    name = 'trav'\n"
        "    def is_dir(self): return True\n"
        "    def is_file(self): return False\n"
        "    def iterdir(self): return [FakeEntry()]\n"
        "    def joinpath(self, *d): return self\n"
        "    def __truediv__(self, c): return self\n"
        "    def open(self, mode='r', *a, **k): raise OSError('nope')\n"
        "    def read_bytes(self): raise OSError('nope')\n"
        "    def read_text(self, encoding=None): raise OSError('nope')\n"
        "def get_dir():\n"
        "    return FakeDir()\n",
        encoding="utf-8",
    )
    _write_dist(site, "trav-pkg", f"[{SCENARIO_CONFIGS_GROUP}]\ntrav = trav_mod:get_dir\n")
    monkeypatch.setattr(sys, "path", [str(site)])
    with pytest.raises(RobotScenarioConfigError, match="Invalid entry"):
        available_scenarios("trav")


@pytest.mark.parametrize(
    ("case", "raw", "match"),
    [
        ("syntax", "{bad json", "Invalid JSON"),
        ("nan", '{"format": "x", "trial": {"duration_s": NaN}}', "Non-finite"),
        ("inf", '{"format": "x", "trial": {"duration_s": Infinity}}', "Non-finite"),
        ("overflow", '{"format": "x", "trial": {"duration_s": 1e400}}', "Non-finite"),
        ("bigint", f'{{"format": "x", "trial": {{"n": {10**400}}}}}', "too large"),
        ("dupkey", '{"format": "x", "format": "y", "trial": {}}', "Duplicate JSON key"),
        ("array", "[]", "JSON object"),
        ("emptyfmt", '{"format": "", "trial": {}}', "non-empty string 'format'"),
        ("wsfmt", '{"format": " x ", "trial": {}}', "no whitespace"),
        ("ctrlfmt", '{"format": "x\\u0000y", "trial": {}}', "no whitespace or control"),
        ("trialtype", '{"format": "x", "trial": []}', "JSON object 'trial'"),
        ("emptyscn", '{"format": "x", "trial": {"scenario": ""}}', "trial.scenario"),
        ("nullscn", '{"format": "x", "trial": {"scenario": null}}', "trial.scenario"),
        ("mismatch", '{"format": "x", "trial": {"scenario": "other@0.2.0"}}', "does not match"),
        ("emptyver", '{"format": "x", "trial": {"scenario": "walk-hallway@"}}', "does not match"),
        ("doubleat", '{"format": "x", "trial": {"scenario": "walk-hallway@0.2.0@x"}}', "match"),
        ("trailws", '{"format": "x", "trial": {"scenario": "walk-hallway@0.2.0 "}}', "whitespace"),
    ],
)
def test_invalid_config_contents_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, case: str, raw: str, match: str
) -> None:
    dist_name = f"bad-json-{case}"
    _write_provider(
        tmp_path,
        dist_name,
        f"bad_json_pkg_{case}",
        "badjson",
        {},
        extra_files={"walk-hallway.json": raw},
    )
    monkeypatch.setattr(sys, "path", [str(tmp_path / dist_name)])
    with pytest.raises(RobotScenarioConfigError, match=match):
        load_scenario_config("badjson", "walk-hallway")


def test_load_scenario_configs_fails_if_any_file_is_invalid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_provider(
        tmp_path,
        "partial-bad",
        "partial_bad_pkg",
        "partialbad",
        {"alpha": _sample_config("alpha@0.1.0")},
        extra_files={"beta.json": "{invalid"},
    )
    monkeypatch.setattr(sys, "path", [str(tmp_path / "partial-bad")])
    with pytest.raises(RobotScenarioConfigError, match="beta"):
        load_scenario_configs("partialbad")


@pytest.mark.parametrize(
    ("config", "match"),
    [
        ({"format": "x", "trial": {"v": float("nan")}}, "finite"),
        ({"format": "x", "trial": {"v": 10**400}}, "too large"),
        ({"format": "x", "trial": {1: "a"}}, "keys must be strings"),
        ({"format": "x", "trial": {"cb": object()}}, "JSON-compatible"),
        ({"format": "x", "trial": {"scenario": "walk-hallway@0.2.0\n"}}, "whitespace"),
        ({"format": "x", "trial": {"scenario": "walk-hallway@0.2.0@extra"}}, "does not match"),
    ],
)
def test_validate_scenario_config_rejects_direct_invalid_values(
    config: dict[str, Any], match: str
) -> None:
    with pytest.raises(RobotScenarioConfigError, match=match):
        validate_scenario_config("walk-hallway", config)


def test_validate_scenario_config_returns_deep_copy_and_allows_unversioned_or_omitted() -> None:
    original = {
        "format": "livingproof-verifier-config/2.0.0",
        "trial": {"scenario": "walk-hallway", "nested": {"duration_s": 27}},
    }
    validated = validate_scenario_config("walk-hallway", original)
    validated["trial"]["nested"]["duration_s"] = 999
    assert original["trial"]["nested"]["duration_s"] == 27

    omitted = {"format": "livingproof-verifier-config/2.0.0", "trial": {}}
    assert validate_scenario_config("walk-hallway", omitted) == omitted


def test_invalid_utf8_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    scn_dir = _write_provider(tmp_path, "bad-utf8", "bad_utf8_pkg", "badutf8", {})
    (scn_dir / "walk-hallway.json").write_bytes(b"\xff\xfe")
    monkeypatch.setattr(sys, "path", [str(tmp_path / "bad-utf8")])
    with pytest.raises(RobotScenarioConfigError, match="Cannot read"):
        load_scenario_config("badutf8", "walk-hallway")


def test_scenarios_import_stays_lazy() -> None:
    script = (
        "import sys\n"
        "import livingproof_robot.scenarios\n"
        "assert 'click' not in sys.modules\n"
        "assert 'jsonschema' not in sys.modules\n"
        "assert 'livingproof_robot.cli' not in sys.modules\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
