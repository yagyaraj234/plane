# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Celery has to replace the entrypoint shell.

Docker sends the stop signal to the container's first process only. A shell
there does not pass it on, so Celery would be killed in the middle of its tasks.
"""

import os
import subprocess
from pathlib import Path

import pytest

BIN_DIR = Path(__file__).resolve().parents[3] / "bin"


@pytest.mark.unit
@pytest.mark.parametrize("script", ["docker-entrypoint-worker.sh", "docker-entrypoint-beat.sh"])
def test_celery_replaces_the_entrypoint_shell(tmp_path, script):
    # Stand-ins for the two commands the script runs; celery reports its own process id
    for name, body in {"python": "exit 0", "celery": "echo $$"}.items():
        command = tmp_path / name
        command.write_text(f"#!/bin/sh\n{body}\n")
        command.chmod(0o755)

    process = subprocess.Popen(
        [str(BIN_DIR / script)],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "CELERY_WORKER_CONCURRENCY": "4"},
        stdout=subprocess.PIPE,
        text=True,
    )
    output, _ = process.communicate(timeout=30)

    assert process.returncode == 0
    assert int(output) == process.pid


@pytest.mark.unit
@pytest.mark.parametrize(
    ("concurrency", "extra_args"),
    [(None, []), ("", []), ("2", ["--concurrency=2"]), ("8", ["--concurrency=8"])],
)
def test_worker_concurrency(tmp_path, concurrency, extra_args):
    for name, body in {"python": "exit 0", "celery": 'printf "%s\\n" "$@"'}.items():
        command = tmp_path / name
        command.write_text(f"#!/bin/sh\n{body}\n")
        command.chmod(0o755)

    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    env.pop("CELERY_WORKER_CONCURRENCY", None)
    if concurrency is not None:
        env["CELERY_WORKER_CONCURRENCY"] = concurrency
    result = subprocess.run(
        [str(BIN_DIR / "docker-entrypoint-worker.sh")], env=env, capture_output=True, text=True, timeout=30
    )

    assert result.returncode == 0
    assert result.stdout.splitlines() == ["-A", "plane", "worker", "-l", "info", *extra_args]


@pytest.mark.unit
@pytest.mark.parametrize("concurrency", ["0", "-1", "abc", "2.5", "2 --loglevel=debug"])
def test_invalid_worker_concurrency_fails_before_startup(tmp_path, concurrency):
    for name in ("python", "celery"):
        command = tmp_path / name
        command.write_text("#!/bin/sh\necho unexpected-startup\n")
        command.chmod(0o755)

    result = subprocess.run(
        [str(BIN_DIR / "docker-entrypoint-worker.sh")],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "CELERY_WORKER_CONCURRENCY": concurrency},
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode != 0
    assert result.stdout == ""
    assert "CELERY_WORKER_CONCURRENCY must be a positive integer" in result.stderr
