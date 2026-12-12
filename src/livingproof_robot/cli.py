# SPDX-License-Identifier: Apache-2.0
"""CLI entry point for livingproof-robot."""

import json

import click

from livingproof_robot import FakeRobot, __version__


@click.group(name="robot")
@click.version_option(version=__version__, prog_name="livingproof-robot")
def robot() -> None:
    """Robot implementation contract and deterministic test doubles."""


@robot.command("probe-fake")
def probe_fake() -> None:
    """Exercise FakeRobot capabilities, input application, and observation."""
    fake = FakeRobot()
    fake.apply({"velocity_command": [0.0, 0.0, 0.0]})
    obs = fake.observe()
    click.echo(
        json.dumps(
            {
                "capabilities": [
                    {"name": cap.name, "version": cap.version} for cap in fake.capabilities()
                ],
                "observation": {"time_s": obs.time_s, "values": obs.values},
            },
            indent=2,
        )
    )
