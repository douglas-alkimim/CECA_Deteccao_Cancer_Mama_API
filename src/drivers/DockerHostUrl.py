"""Normalize host-local URLs at the infrastructure boundary."""

import os
from urllib.parse import urlparse, urlunparse


def rewriteLocalhostForDocker(url: str) -> str:
    """Reescreve localhost/127.0.0.1 para o gateway do host (ex.: Docker Desktop)."""
    gateway = os.getenv("DOCKER_HOST_GATEWAY", "").strip()
    if not gateway:
        return url

    parsed = urlparse(url)
    if parsed.hostname not in {"localhost", "127.0.0.1"}:
        return url

    port = f":{parsed.port}" if parsed.port else ""
    new_netloc = f"{gateway}{port}"
    return urlunparse(parsed._replace(netloc=new_netloc))
