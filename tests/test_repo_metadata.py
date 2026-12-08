# SPDX-License-Identifier: Apache-2.0
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_GUIDELINES_MARKER = "<!-- renovate: guidelines -->"
_GUIDELINES_LINK_RE = re.compile(
    r"\[collaboration-guidelines (v\d+\.\d+\.\d+)\]"
    r"\(https://github\.com/Living-Proof-Labs/collaboration-guidelines/blob/(v\d+\.\d+\.\d+)/AGENTS\.md\)"
)
_GUIDELINES_URL_RE = re.compile(
    r"https://github\.com/Living-Proof-Labs/collaboration-guidelines/blob/(v\d+\.\d+\.\d+)/"
)


def test_license_files_exist_at_repo_root() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    license_files = pyproject["project"].get("license-files", [])
    assert license_files, "pyproject.toml must declare at least one license-files entry"
    for entry in license_files:
        path = ROOT / entry
        assert path.is_file(), f"Declared license file does not exist: {entry}"


def test_agents_guidelines_pin_is_consistent() -> None:
    lines = (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    marker_indices = [i for i, line in enumerate(lines) if line.strip() == _GUIDELINES_MARKER]
    assert len(marker_indices) == 1, (
        f"Expected exactly one {_GUIDELINES_MARKER!r} marker in AGENTS.md"
    )
    link_index = marker_indices[0] + 1
    assert link_index < len(lines), "AGENTS.md ends immediately after renovate guidelines marker"

    match = _GUIDELINES_LINK_RE.search(lines[link_index])
    assert match is not None, (
        f"Expected collaboration-guidelines link on line {link_index + 1} of AGENTS.md"
    )
    label_version, url_version = match.groups()
    assert label_version == url_version, (
        f"AGENTS.md guidelines label ({label_version}) and URL ({url_version}) disagree"
    )

    all_url_versions = _GUIDELINES_URL_RE.findall("\n".join(lines))
    assert all_url_versions, "Expected at least one collaboration-guidelines URL in AGENTS.md"
    assert set(all_url_versions) == {url_version}, (
        f"AGENTS.md has inconsistent collaboration-guidelines URLs: {sorted(set(all_url_versions))}"
    )
