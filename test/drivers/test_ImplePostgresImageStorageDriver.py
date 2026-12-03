import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from src.drivers.ImplePostgresImageStorageDriver import ImplePostgresImageStorageDriver
from src.dto.ResolveImagePathDriverDTO import ResolveImagePathDriverDTO


class SourceHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0].endswith("/5"):
            time.sleep(5.5)
        code = {"1": 200, "2": 404, "3": 503, "4": 403}.get(self.path.split("?")[0].rsplit("/", 1)[-1], 404)
        self.send_response(code)
        self.send_header("Content-Type", "image/png")
        self.end_headers()
        try:
            self.wfile.write(b"synthetic")
        except (BrokenPipeError, ConnectionResetError):
            pass  # The timeout test intentionally closes the connection.

    def log_message(self, *args):
        pass


@pytest.fixture
def source():
    server = ThreadingHTTPServer(("127.0.0.1", 0), SourceHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/images"
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture
def database():
    url = os.environ.get("IMAGE_SOURCE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("requires isolated IMAGE_SOURCE_TEST_DATABASE_URL")
    parsed = make_url(url)
    assert parsed.host in {"127.0.0.1", "localhost"} and parsed.database == "image_source_test_disposable", "requires the designated local disposable database"
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS app_users (id uuid PRIMARY KEY, image_base_url text, is_active boolean NOT NULL)"))
    yield engine, url
    engine.dispose()


def addOwner(engine, base, active=True):
    owner = str(uuid4())
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO app_users (id, image_base_url, is_active) VALUES (:id, :base, :active)"), {"id": owner, "base": base, "active": active})
    return owner


@pytest.mark.parametrize("image_id,status,code", [(1, "available", None), (2, "missing", "image_not_found"), (3, "unavailable", "image_source_unavailable"), (4, "unavailable", "image_source_unavailable")])
def test_http_resolution(database, source, image_id, status, code, caplog):
    engine, url = database
    owner = addOwner(engine, source + "?secret=fixture-secret")
    result = ImplePostgresImageStorageDriver(url).resolveImagePath(ResolveImagePathDriverDTO(owner, image_id))
    assert (result.source_status, result.exists, result.error_code) == (status, status == "available", code)
    if status == "available":
        assert result.image_path == f"{source}/{image_id}?secret=fixture-secret"
        assert result.content_type == "image/png"
    else:
        assert result.image_path == ""
        assert "fixture-secret" not in repr(result) + caplog.text
        assert source not in repr(result) + caplog.text


def test_timeout_unreachable_and_invalid_sources_are_not_missing(database, source, caplog):
    engine, url = database
    driver = ImplePostgresImageStorageDriver(url)
    for base, image_id in ((source + "?token=fixture-secret", 5),
                           ("http://127.0.0.1:1/private?token=fixture-secret", 1),
                           ("file:///private", 1)):
        result = driver.resolveImagePath(ResolveImagePathDriverDTO(addOwner(engine, base), image_id))
        assert (result.source_status, result.error_code, result.image_path) == ("unavailable", "image_source_unavailable", "")
        assert "fixture-secret" not in repr(result) + caplog.text
        assert base not in repr(result) + caplog.text


def test_database_failure_is_safe_and_unavailable(caplog):
    driver = ImplePostgresImageStorageDriver("postgresql://wave3a:fixture-secret@127.0.0.1:1/wave3a?connect_timeout=1")
    result = driver.resolveImagePath(ResolveImagePathDriverDTO(str(uuid4()), 1))
    assert (result.source_status, result.error_code, result.image_path) == ("unavailable", "image_source_unavailable", "")
    assert "fixture-secret" not in repr(result) + caplog.text

