import os
import signal
import subprocess
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryFile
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
    # Polling communicate() can time out before a child has drained a stdin pipe.
    # A seekable input lets even a slow-starting CLI read the complete prompt.
    with TemporaryFile(dir=directory) as source:
        source.write(payload.encode("utf-8"))
        source.seek(0)
        return _run(command, source, directory, env, timeout)


def _run(command, source, directory, env, timeout):
    with subprocess.Popen(
        command,
        cwd=directory,
        env=env,
        start_new_session=True,
        stdin=source,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    ) as process:
        active = claim_active.get()
        deadline = monotonic() + timeout if timeout is not None else None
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
                    output, _ = process.communicate(timeout=interval)
                    break
                except subprocess.TimeoutExpired:
                    if deadline is not None and monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(command, timeout) from None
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
