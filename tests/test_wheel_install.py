# SPDX-License-Identifier: Apache-2.0
import json
import os
import shutil
import subprocess
import sys
import zipfile
from importlib.metadata import entry_points
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _runtime_distributions(root: str = "livingproof-robot") -> list[str]:
    """Every distribution the installed project needs at run time on this interpreter.

    The project's requirements are followed through the installed metadata, and a
    requirement whose marker does not hold here is skipped: typing-extensions is needed
    by referencing only below Python 3.13, so it is not installed on 3.13 and later.
    """
    from importlib.metadata import distribution

    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    seen: dict[str, str] = {}
    pending = [root]
    while pending:
        for spec in distribution(pending.pop()).requires or ():
            requirement = Requirement(spec)
            if requirement.marker is not None and not requirement.marker.evaluate({"extra": ""}):
                continue
            key = canonicalize_name(requirement.name)
            if key not in seen:
                seen[key] = requirement.name
                pending.append(requirement.name)
    return sorted(seen.values())


def _supply_local_distributions(python: Path) -> None:
    """Copy the project's installed runtime distributions into a clean interpreter."""
    from importlib.metadata import distribution

    site_query = subprocess.run(
        [str(python), "-c", "import site; print(site.getsitepackages()[0])"],
        capture_output=True,
        text=True,
        check=True,
    )
    site = Path(site_query.stdout.strip())
    for name in _runtime_distributions():
        dist = distribution(name)
        for file in dist.files or ():
            source = Path(dist.locate_file(file)).resolve()
            if file.parts[0] == ".." or not source.is_file():
                continue
            target = site / file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


def test_entry_point_registered():
    eps = [ep for ep in entry_points(group="livingproof.commands") if ep.name == "robot"]
    assert len(eps) == 1
    assert eps[0].value == "livingproof_robot.cli:robot"


def test_clean_wheel_install(tmp_path):
    dist_dir = tmp_path / "dist"
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist_dir)],
        cwd=ROOT,
        check=True,
    )
    (wheel,) = dist_dir.glob("livingproof_robot-*.whl")

    with zipfile.ZipFile(wheel) as zf:
        names = zf.namelist()
        license_entries = [name for name in names if name.endswith(".dist-info/licenses/LICENSE")]
        assert len(license_entries) == 1, f"Expected dist-info/licenses/LICENSE in wheel: {names}"
        wheel_license = zf.read(license_entries[0]).decode("utf-8")
        assert "Apache License" in wheel_license
        assert "Version 2.0, January 2004" in wheel_license

        metadata_entries = [name for name in names if name.endswith(".dist-info/METADATA")]
        assert len(metadata_entries) == 1
        metadata = zf.read(metadata_entries[0]).decode("utf-8")
        assert "License-Expression: Apache-2.0" in metadata.splitlines()

    venv_dir = tmp_path / "venv"
    subprocess.run(["uv", "venv", "--python", sys.executable, str(venv_dir)], check=True)
    bin_dir = venv_dir / ("Scripts" if os.name == "nt" else "bin")
    python = bin_dir / "python"
    cli_bin = bin_dir / "livingproof-robot"

    subprocess.run(
        ["uv", "pip", "install", "--python", str(python), "--no-cache", str(wheel)],
        check=True,
    )

    res = subprocess.run([str(cli_bin), "probe-fake"], capture_output=True, text=True, check=True)
    assert '"locomotion"' in res.stdout

    probe = (
        "from importlib.metadata import entry_points; "
        "entries = entry_points(group='livingproof.commands', name='robot'); "
        "assert len(entries) == 1, entries; "
        "next(iter(entries)).load().main(['probe-fake'], standalone_mode=False)"
    )
    plugin = subprocess.run(
        [str(python), "-I", "-c", probe], capture_output=True, text=True, check=False
    )
    assert plugin.returncode == 0, plugin.stderr
    assert plugin.stdout == res.stdout

    # The schemas are package data: the installed wheel validates with them (#25).
    schema_probe = (
        "from livingproof_robot import FakeRobot, RobotSchemaError, validate_model\n"
        "config = FakeRobot().model().to_config()\n"
        "validate_model(config)\n"
        "try:\n"
        "    validate_model({**config, 'mass': 1})\n"
        "except RobotSchemaError as error:\n"
        "    print(error)\n"
    )
    checked = subprocess.run(
        [str(python), "-I", "-c", schema_probe], capture_output=True, text=True, check=False
    )
    assert checked.returncode == 0, checked.stderr
    assert "'mass' was unexpected" in checked.stdout


def test_installed_wheel_resolves_mock_robot(tmp_path):
    dist_dir = tmp_path / "dist"
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(dist_dir)],
        cwd=ROOT,
        check=True,
        env={**os.environ, "UV_OFFLINE": "1"},
    )
    (wheel,) = dist_dir.glob("livingproof_robot-*.whl")

    venv_dir = tmp_path / "venv"
    offline = {**os.environ, "UV_OFFLINE": "1"}
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(venv_dir)],
        check=True,
        env=offline,
    )
    python = venv_dir / ("Scripts" if os.name == "nt" else "bin") / "python"
    subprocess.run(
        ["uv", "pip", "install", "--python", str(python), "--offline", "--no-deps", str(wheel)],
        check=True,
        env=offline,
    )
    _supply_local_distributions(python)

    probe = (
        "import json\n"
        "import click\n"
        "from importlib.metadata import entry_points\n"
        "from livingproof_robot import FakeRobot, Robot, load_robot\n"
        "first = load_robot('mock')\n"
        "second = load_robot('mock')\n"
        "entries = list(entry_points(group='livingproof.robots'))\n"
        "mock_entries = [ep for ep in entries if ep.name == 'mock']\n"
        "print(json.dumps({\n"
        "    'fake': isinstance(first, FakeRobot),\n"
        "    'robot': isinstance(first, Robot),\n"
        "    'distinct': first is not second,\n"
        "    'group_count': len(entries),\n"
        "    'mock_count': len(mock_entries),\n"
        "    'dist': mock_entries[0].dist.name if len(mock_entries) == 1 else None,\n"
        "}))\n"
    )
    result = subprocess.run(
        [str(python), "-I", "-c", probe],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "fake": True,
        "robot": True,
        "distinct": True,
        "group_count": 1,
        "mock_count": 1,
        "dist": "livingproof-robot",
    }
