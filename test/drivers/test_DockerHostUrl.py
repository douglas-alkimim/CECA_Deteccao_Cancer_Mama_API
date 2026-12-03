import os

from src.drivers.DockerHostUrl import rewriteLocalhostForDocker


def test_rewrite_localhost_when_gateway_configured(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST_GATEWAY", "host.docker.internal")
    assert (
        rewriteLocalhostForDocker("http://localhost:4500/1")
        == "http://host.docker.internal:4500/1"
    )


def test_no_rewrite_without_gateway(monkeypatch):
    monkeypatch.delenv("DOCKER_HOST_GATEWAY", raising=False)
    assert rewriteLocalhostForDocker("http://localhost:4500/1") == "http://localhost:4500/1"
