from dataclasses import dataclass


@dataclass(frozen=True)
class TelemetryEventDriverDTO:
    """Internal safe event fields; no payload, class/score, prompt or arbitrary data."""

    event: str
    correlation_id: str | None = None
    laudo_id: str | None = None
    actor_id: str | None = None
    worker_id: str | None = None
    attempt_id: str | None = None
    attempt_count: int | None = None
    status: str | None = None
    previous_status: str | None = None
    model_version: str | None = None
    llm_version: str | None = None
    prompt_version: str | None = None
    prompt_hash: str | None = None
    config_hash: str | None = None
    provider_requested: str | None = None
    provider_effective: str | None = None
    model_effective: str | None = None
    duration_ms: float | None = None
    fallback: bool | None = None
    error_code: str | None = None
