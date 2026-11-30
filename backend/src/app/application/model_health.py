from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from logging import getLogger
from threading import Lock
from time import monotonic
from typing import Literal

Status = Literal["available", "unavailable", "unconfigured", "not_cached"]


@dataclass(frozen=True)
class ModelProbe:
    model: str
    purpose: str
    run: Callable[[], Status]


@dataclass(frozen=True)
class ModelResult:
    model: str
    purpose: str
    status: Status


@dataclass(frozen=True)
class HealthReport:
    checked_at: datetime
    models: list[ModelResult]


def check_model(probe: ModelProbe) -> ModelResult:
    try:
        status = probe.run()
    except Exception as error:  # noqa: BLE001 -- isolate each dependency check
        # Provider errors can carry credentials, paths or private account details.
        getLogger(__name__).warning(
            "Model check failed for %s (%s)", probe.model, type(error).__name__
        )
        status = "unavailable"
    return ModelResult(probe.model, probe.purpose, status)


class ModelHealth:
    def __init__(self, probes: Callable[[], list[ModelProbe]]):
        self.probes = probes
        self.lock = Lock()
        self.cached: HealthReport | None = None
        self.expires = 0.0

    def report(self) -> HealthReport:
        with self.lock:
            if self.cached and monotonic() < self.expires:
                return self.cached
            with ThreadPoolExecutor(max_workers=8) as workers:
                results = list(workers.map(check_model, self.probes()))
            self.cached = HealthReport(datetime.now(UTC), results)
            self.expires = monotonic() + 60
            return self.cached
