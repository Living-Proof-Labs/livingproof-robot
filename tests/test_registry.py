# SPDX-License-Identifier: Apache-2.0
import subprocess
import sys
from pathlib import Path

import pytest

import livingproof_robot
from livingproof_robot import FakeRobot, Robot, RobotResolutionError, load_robot

FAKE = "livingproof_robot.contract:FakeRobot"
OTHER = "other_provider.factory:build"


def write_dist(root: Path, dist_name: str, entry_points: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    folder = root / f"{dist_name.replace('-', '_')}-1.0.dist-info"
    folder.mkdir()
    folder.joinpath("METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {dist_name}\nVersion: 1.0\n",
        encoding="utf-8",
    )
    folder.joinpath("entry_points.txt").write_text(entry_points, encoding="utf-8")


def test_resolver_exports():
    assert livingproof_robot.load_robot is load_robot
    assert "load_robot" in livingproof_robot.__all__
    assert "RobotResolutionError" in livingproof_robot.__all__
    assert "available_robots" in livingproof_robot.__all__
    assert issubclass(RobotResolutionError, LookupError)


def test_load_robot_returns_a_fresh_instance():
    first = load_robot("mock")
    second = load_robot("mock")
    assert isinstance(first, FakeRobot)
    assert isinstance(first, Robot)
    assert first is not second
    first.apply({"velocity_command": [1.0, 0.0, 0.0]})
    assert first.applied_inputs == [{"velocity_command": [1.0, 0.0, 0.0]}]
    assert second.applied_inputs == []


def test_unknown_robot_names_available_robots(monkeypatch, tmp_path):
    write_dist(
        tmp_path,
        "sample-robots",
        """\
[livingproof.robots]
mock = missing_mock:build
zeta = missing_zeta:build
alpha = missing_alpha:build
Bad = missing_bad:build
""",
    )
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    with pytest.raises(RobotResolutionError) as exc:
        load_robot("nope")
    message = str(exc.value)
    assert isinstance(exc.value, LookupError)
    assert "nope" in message
    assert "alpha, mock, zeta" in message
    assert "Bad" not in message


def test_unknown_robot_reports_none_installed(monkeypatch, tmp_path):
    write_dist(tmp_path, "empty-dist", "")
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    with pytest.raises(RobotResolutionError) as exc:
        load_robot("nope")
    message = str(exc.value)
    assert "nope" in message
    assert "none installed" in message


@pytest.mark.parametrize("name", ["Mock", "bad_name", "9robot", "-no"])
def test_invalid_robot_name(name):
    with pytest.raises(RobotResolutionError) as exc:
        load_robot(name)
    message = str(exc.value)
    assert "Invalid robot name" in message
    assert name in message


@pytest.mark.parametrize(
    ("robot_name", "value_a", "value_b"),
    [
        ("mock", FAKE, OTHER),
        ("mock", FAKE, FAKE),
        ("walker", FAKE, OTHER),
        ("walker", FAKE, FAKE),
    ],
)
def test_duplicate_providers_fail(monkeypatch, tmp_path, robot_name, value_a, value_b):
    path_a = tmp_path / "a"
    path_b = tmp_path / "b"
    write_dist(path_a, "provider-a", f"[livingproof.robots]\n{robot_name} = {value_a}\n")
    write_dist(path_b, "provider-b", f"[livingproof.robots]\n{robot_name} = {value_b}\n")
    for ordered in ((path_a, path_b), (path_b, path_a)):
        monkeypatch.setattr(sys, "path", [str(path) for path in ordered])
        with pytest.raises(RobotResolutionError) as exc:
            load_robot(robot_name)
        message = str(exc.value)
        assert robot_name in message
        assert "provider-a" in message
        assert "provider-b" in message
        assert value_a in message
        assert value_b in message


def test_load_failure_is_wrapped(monkeypatch, tmp_path):
    write_dist(
        tmp_path,
        "broken-provider",
        "[livingproof.robots]\nghost = missing_robot_provider:build\n",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(RobotResolutionError) as exc:
        load_robot("ghost")
    message = str(exc.value)
    assert "ghost" in message
    assert "ModuleNotFoundError" in message


def test_provider_result_must_be_a_robot(monkeypatch, tmp_path):
    (tmp_path / "plain_provider.py").write_text(
        "def build():\n    return {'standing': True}\n",
        encoding="utf-8",
    )
    write_dist(
        tmp_path,
        "plain-provider",
        "[livingproof.robots]\nplain = plain_provider:build\n",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(RobotResolutionError) as exc:
        load_robot("plain")
    message = str(exc.value)
    assert "plain" in message
    assert "did not return a Robot" in message


def test_provider_must_be_callable(monkeypatch, tmp_path):
    (tmp_path / "stone_provider.py").write_text("VALUE = 1\n", encoding="utf-8")
    write_dist(
        tmp_path,
        "stone-provider",
        "[livingproof.robots]\nstone = stone_provider:VALUE\n",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(RobotResolutionError) as exc:
        load_robot("stone")
    message = str(exc.value)
    assert "stone" in message
    assert "not callable" in message


def test_registry_import_does_not_load_click():
    script = (
        "import sys\n"
        "import livingproof_robot.registry\n"
        "assert 'click' not in sys.modules\n"
        "assert 'livingproof_robot.cli' not in sys.modules\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
