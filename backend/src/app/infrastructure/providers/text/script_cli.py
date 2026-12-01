import os
import signal
import subprocess
from contextlib import suppress
from pathlib import Path
from time import monotonic

from app.application.videos.cancellation import claim_active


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
        active = claim_active.get()
        deadline = monotonic() + timeout if timeout is not None else None
        input_text = payload
        try:
            while True:
                if active and not active():
                    raise CliFailure("Video stage stopped", "")
                remaining = (
                    max(0, deadline - monotonic()) if deadline is not None else None
                )
                interval = remaining
                if active:
                    interval = min(2, remaining) if remaining is not None else 2
                try:
                    output, _ = process.communicate(input_text, timeout=interval)
                    break
                except subprocess.TimeoutExpired:
                    if deadline is not None and monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(command, timeout) from None
                    input_text = None
        except BaseException as error:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            output, _ = process.communicate()
            if isinstance(error, (subprocess.TimeoutExpired, CliFailure)):
                error.output = output
            raise
        if process.returncode:
            raise CliFailure(
                f"{command[0]} exited with status {process.returncode}", output
            )
    return output
