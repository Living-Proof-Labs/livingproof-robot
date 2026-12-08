# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_states_resolver_and_omits_stale_phrase():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "not yet implemented" not in readme.lower()
    assert "load_robot" in readme
    assert "mock" in readme
