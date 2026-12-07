# SPDX-License-Identifier: Apache-2.0
import json

from click.testing import CliRunner

from livingproof_robot.cli import robot


def test_help_and_probe_fake():
    runner = CliRunner()
    help_res = runner.invoke(robot, ["--help"])
    assert help_res.exit_code == 0
    assert "probe-fake" in help_res.output

    probe_res = runner.invoke(robot, ["probe-fake"])
    assert probe_res.exit_code == 0, probe_res.output
    data = json.loads(probe_res.output)
    assert data["capabilities"][0]["name"] == "locomotion"
    assert data["observation"]["values"]["standing"] is True
