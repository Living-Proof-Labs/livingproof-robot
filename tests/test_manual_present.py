# SPDX-License-Identifier: Apache-2.0
"""Fail if the repository manual scaffold or Pages deploy workflow is removed."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_repository_manual_is_present() -> None:
    for rel in (
        "docs/index.md",
        "docs/contribute.md",
        ".github/actions/stage-docs-theme/action.yml",
        "tools/manual/build.py",
        "tools/manual/mkdocs.yml",
        ".github/workflows/manual.yml",
    ):
        assert (ROOT / rel).is_file(), f"missing manual file: {rel}"
    wrapper = (ROOT / ".github/actions/stage-docs-theme/action.yml").read_text()
    assert (
        "Living-Proof-Labs/living-proof-labs.github.io@67d26fa686d69dc5b726962b364dcdfc776836ed"
        in wrapper
    )
    manual_yml = (ROOT / ".github/workflows/manual.yml").read_text()
    assert "./.github/actions/stage-docs-theme" in manual_yml
    release_yml = (ROOT / ".github/workflows/release.yml").read_text()
    assert "./.github/actions/stage-docs-theme" in release_yml
    assert "deploy-docs:" in release_yml, "missing deploy-docs job in release.yml"
