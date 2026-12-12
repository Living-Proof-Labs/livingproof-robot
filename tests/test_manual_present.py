# SPDX-License-Identifier: Apache-2.0
"""Fail if the repository manual scaffold or Pages deploy workflow is removed."""

from __future__ import annotations

import shlex
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_repository_manual_is_present() -> None:
    for rel in (
        "docs/index.md",
        "docs/contribute.md",
        "tools/manual/build.py",
        "tools/manual/mkdocs.yml",
        ".github/workflows/manual.yml",
    ):
        assert (ROOT / rel).is_file(), f"missing manual file: {rel}"
    shared = "Living-Proof-Labs/living-proof-labs.github.io/.github/actions/build-manual@"
    manual_yml = (ROOT / ".github/workflows/manual.yml").read_text()
    assert shared in manual_yml, "manual.yml must use shared build-manual action"
    release_yml = (ROOT / ".github/workflows/release.yml").read_text()
    assert shared in release_yml, "release.yml must use shared build-manual action"
    assert "deploy-docs:" in release_yml, "missing deploy-docs job in release.yml"


def test_manual_lock_can_be_read_by_renovate_pip_compile() -> None:
    lock_path = Path("tools/manual/requirements.lock")
    source_path = lock_path.with_suffix(".in")
    header = (ROOT / lock_path).read_text().splitlines()[1]
    assert header.startswith("#    ")
    command = shlex.split(header.removeprefix("#    "))

    assert command[:3] == ["uv", "pip", "compile"]
    assert "--generate-hashes" in command
    assert any(arg.startswith("--python-version=") for arg in command)
    assert "--python-version" not in command
    assert "-o" not in command and "--output-file" not in command
    assert f"--output-file={lock_path.as_posix()}" in command
    assert [arg for arg in command[3:] if not arg.startswith("-")] == [source_path.as_posix()]
    assert (ROOT / source_path).is_file()
