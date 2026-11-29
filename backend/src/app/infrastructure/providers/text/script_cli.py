import os
import signal
import subprocess
from pathlib import Path


class CliFailure(RuntimeError):
    def __init__(self, message: str, output: str):
        super().__init__(message)
        self.output = output


def run_cli(
    command: list[str],
    payload: str,
    directory: Path,
    key_env: dict[str, str],
    *,
    timeout: int | None = 120,
) -> str:
    """Run one isolated CLI session, including its launcher and native children."""
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(directory),
        "TMPDIR": str(directory),
        **key_env,
    }
    with subprocess.Popen(
        command,
        cwd=directory,
        env=env,
        start_new_session=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    ) as process:
        try:
            output, _ = process.communicate(payload, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            os.killpg(process.pid, signal.SIGKILL)
            output, _ = process.communicate()
            error.output = output
            raise
        if process.returncode:
            raise CliFailure(
                f"{command[0]} exited with status {process.returncode}", output
            )
    return output
