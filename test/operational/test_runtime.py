"""Real API/Celery/PG/Redis operation with deliberately synthetic v0 inference.

Execute only through run.ps1, which provisions fresh PG16/Redis7 containers with
no host ports, volumes, external network, real providers or credentials.
"""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

from celery import Celery
import httpx
from PIL import Image
import pytest
from redis import Redis
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


ROOT = Path(__file__).resolve().parents[2]
OWNER = "11111111-1111-1111-1111-111111111111"
PRIVATE = "SYNTHETIC_PATIENT_CONTEXT_SENTINEL"
TOKEN = "operational-synthetic-token"


def eventually(function, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = function()
            if result:
                return result
        except (httpx.HTTPError, OSError):
            pass
        time.sleep(0.1)
    raise AssertionError("operational condition did not become true before deadline")


def freePort():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Runtime:
    def __init__(self, directory, database_url, redis_url):
        self.directory = directory
        self.processes = []
        self.handles = []
        self.schema = "operational_" + uuid4().hex
        self.admin = create_engine(database_url)
        with self.admin.begin() as connection:
            connection.execute(text('CREATE SCHEMA "' + self.schema + '"'))
        self.url = make_url(database_url).update_query_dict({"options": "-csearch_path=" + self.schema}).render_as_string(hide_password=False)
        self.engine = create_engine(self.url)
        self.redis = Redis.from_url(redis_url)
        self.redis.flushdb()  # run.ps1 owns the entire fresh Redis process.
        self.env = {**os.environ, "DATABASE_URL": database_url, "PGOPTIONS": "-csearch_path=" + self.schema, "REDIS_URL": redis_url,
                    "CELERY_BROKER_URL": redis_url, "AUTH_DEV_TOKEN": TOKEN,
                    "TEXTUAL_REPORT_DRIVER": "template", "PYTHONDONTWRITEBYTECODE": "1",
                    "WORKER_HEARTBEAT_INTERVAL_SECONDS": "1", "WORKER_HEARTBEAT_TTL_SECONDS": "6",
                    "WORKER_LEASE_SECONDS": "3", "WORKER_RETRY_BASE_SECONDS": "1",
                    "WORKER_RETRY_MAX_SECONDS": "2", "INFERENCE_TIMEOUT_SECONDS": "15",
                    "OPERATIONAL_PROBE_DIRECTORY": str(directory), "PYTHONPATH": str(ROOT)}
        # No inherited model/provider selection and no .env loading from the host.
        for key in ("MODEL_CONFIG_PATH", "MODEL_CONFIG_PATHS_JSON", "MODEL_CHECKPOINT_PATH",
                    "CODEX_API_KEY", "CODEX_AUTH_DIRECTORY", "GEMINI_API_KEY"):
            self.env.pop(key, None)
        subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"], env=self.env,
                       cwd=ROOT, capture_output=True, check=True)
        image = io.BytesIO()
        Image.new("RGB", (12, 12), (71, 29, 153)).save(image, format="PNG")
        data = image.getvalue()

        class Source(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.source = ThreadingHTTPServer(("127.0.0.1", 0), Source)
        threading.Thread(target=self.source.serve_forever, daemon=True).start()
        self.source_url = "http://127.0.0.1:" + str(self.source.server_port)
        with self.engine.begin() as connection:
            connection.execute(text("INSERT INTO app_users (id,name,image_base_url,is_active) VALUES (:id,'Synthetic operational',:url,true)"),
                               {"id": OWNER, "url": self.source_url})
        self.apis = []
        for index in range(2):
            port = freePort()
            # Deliberately use Uvicorn's default access-log setting: the app
            # must prevent raw URLs from appearing even without the CLI flag.
            self.spawn([sys.executable, "-m", "uvicorn", "src.entrypoints.api:app", "--host", "127.0.0.1", "--port", str(port)], "api" + str(index))
            client = httpx.Client(base_url="http://127.0.0.1:" + str(port), timeout=3,
                                  headers={"Authorization": "Bearer " + TOKEN})
            self.apis.append(client)
            eventually(lambda: client.get("/live").status_code == 200)
        self.queue = Celery("operational_probe", broker=redis_url)

    def spawn(self, command, label, **environment):
        stream = (self.directory / (label + ".log")).open("a")
        self.handles.append(stream)
        process = subprocess.Popen(command, cwd=ROOT, env={**self.env, **environment}, stdout=stream, stderr=subprocess.STDOUT)
        self.processes.append(process)
        return process

    def worker(self, **environment):
        label = "worker" + str(len(self.processes))
        process = self.spawn([sys.executable, str(Path(__file__).with_name("worker_probe.py"))],
                             label, **environment)
        eventually(lambda: '"event":"worker.ready"' in (self.directory / (label + ".log")).read_text())
        eventually(lambda: self.apis[0].get("/ready").status_code == 200)
        return process

    def mode(self, value):
        (self.directory / "mode").write_text(value)

    def create(self, index=0):
        correlation = str(uuid4())
        response = self.apis[index].post("/api/v1/laudo", json={"image_id": 1,
            "model": {"pre_diagnosis_version": "v0", "llm_version": "v1"},
            "patient_context": {"synthetic": PRIVATE}}, headers={"X-Correlation-Id": correlation})
        assert response.status_code == 202, response.text
        report_id = response.json()["laudo_id"]
        assert self.row(report_id)["publication_state"] == "confirmed"
        return report_id, correlation

    def row(self, report_id):
        with self.engine.connect() as connection:
            return dict(connection.execute(text("SELECT * FROM histopathology_reports WHERE id=:id"), {"id": report_id}).mappings().one())

    def finished(self, report_id, timeout=45):
        return eventually(lambda: self.row(report_id) if self.row(report_id)["status"] == "finish" else None, timeout)

    def calls(self):
        path = self.directory / "calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def duplicate(self, report_id):
        self.queue.send_task("process_histopathology_report", args=[{"laudo_id": report_id}], queue="histopathology", delivery_mode=2)

    def actions(self, report_id):
        with self.engine.connect() as connection:
            rows = connection.execute(text("SELECT action, details FROM audit_logs WHERE target_id=:id ORDER BY created_at"), {"id": report_id}).mappings().all()
            return rows

    def consistent(self, report_id, attempts, timeout=45):
        row = self.finished(report_id, timeout=timeout)
        assert row["attempt_count"] == attempts
        assert row["current_attempt_id"] is None
        assert row["payload"]["input_image_base64"] and row["heatmap_base64"]
        with self.engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM inference_results WHERE report_id=:id"), {"id": report_id}).scalar_one() == 1
            assert connection.execute(text("SELECT count(*) FROM audit_logs WHERE target_id=:id AND action='laudo.finished'"), {"id": report_id}).scalar_one() == 1

    def close(self):
        for process in reversed(self.processes):
            if process.poll() is None:
                process.terminate()
        for process in self.processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        for client in self.apis:
            client.close()
        self.source.shutdown()
        self.source.server_close()
        self.queue.close()
        self.redis.flushdb()
        self.redis.close()
        self.engine.dispose()
        with self.admin.begin() as connection:
            connection.execute(text('DROP SCHEMA "' + self.schema + '" CASCADE'))
        self.admin.dispose()
        for stream in self.handles:
            stream.close()


@pytest.fixture
def runtime(tmp_path):
    url = os.environ.get("OPERATIONAL_DATABASE_URL")
    redis_url = os.environ.get("OPERATIONAL_REDIS_URL")
    if not url or not redis_url:
        pytest.skip("requires fresh disposable operational PostgreSQL/Redis; use run.ps1")
    database = make_url(url)
    assert database.database == "operational_test_disposable" and database.host == "127.0.0.1"
    assert redis_url == "redis://127.0.0.1:6379/15"
    suite = Runtime(tmp_path, url, redis_url)
    try:
        yield suite
    finally:
        suite.close()


def test_startup_reuse_readiness_audit_telemetry_and_privacy(runtime):
    suite = runtime
    contract_failures = []
    assert suite.apis[0].get("/live", params={"patient": PRIVATE}).status_code == 200
    assert suite.apis[0].get("/ready").status_code == 503
    assert suite.apis[0].get("/health").status_code == 503
    worker = suite.worker()
    reports = [suite.create() for _ in range(2)]
    for report_id, correlation in reports:
        suite.consistent(report_id, 1)
        response = suite.apis[0].get("/api/v1/laudo/" + report_id)
        assert response.status_code == 200
        assert PRIVATE not in response.text
        status = suite.apis[1].get("/api/v1/laudo/" + report_id + "/status")
        assert status.json()["progress"] is None
        actions = suite.actions(report_id)
        assert {"laudo.processing_started", "laudo.stage_changed", "laudo.finished"} <= {item["action"] for item in actions}
        assert {"report.create", "laudo.created"} & {item["action"] for item in actions}
        if correlation not in json.dumps([dict(item) for item in actions], default=str):
            contract_failures.append("audit correlation_id absent for " + report_id)
    calls = suite.calls()
    loads = [call for call in calls if call["kind"] == "load"]
    inference = [call for call in calls if call["kind"] == "inference"]
    assert len(loads) == 1 and len(inference) == 2
    assert all(call["instance"] == loads[0]["instance"] and call["pid"] == worker.pid for call in inference)
    logs = "\n".join(path.read_text() for path in suite.directory.glob("*.log"))
    events = []
    for line in logs.splitlines():
        start = line.find('{"timestamp"')
        if start >= 0:
            events.append(json.loads(line[start:]))
    assert any(item.get("event") == "worker.ready" for item in events)
    assert any(item.get("name") == "api_requests_total" for item in events)
    required_events = {"laudo.created", "laudo.processing_started", "laudo.stage_changed",
                       "laudo.inference_finished", "heatmap.unavailable", "report.generated", "laudo.finished"}
    missing_events = required_events - {item.get("event") for item in events}
    if missing_events:
        contract_failures.append("pipeline telemetry events absent: " + ", ".join(sorted(missing_events)))
    required_metrics = {"reports_created_total", "reports_finished_total", "inference_duration_ms",
                        "llm_generation_duration_ms", "active_workers", "queue_depth"}
    missing_metrics = required_metrics - {item.get("name") for item in events}
    if missing_metrics:
        contract_failures.append("pipeline telemetry metrics absent: " + ", ".join(sorted(missing_metrics)))
    for value in (PRIVATE, TOKEN, suite.source_url, "SYNTHETIC_PRIVATE_EXCEPTION_SENTINEL"):
        assert value not in logs
    for report_id, _ in reports:
        assert suite.row(report_id)["payload"]["input_image_base64"] not in logs
    worker.kill()
    worker.wait(timeout=5)
    eventually(lambda: suite.apis[0].get("/ready").status_code == 503, timeout=12)
    assert suite.apis[0].get("/live").status_code == 200
    suite.worker()
    assert suite.apis[1].get("/health").status_code == 200
    assert not contract_failures, "; ".join(contract_failures)


def test_retry_reexecutes_and_timeout_exit75_is_restarted_by_supervisor(runtime):
    suite = runtime
    suite.mode("timeout_once")
    worker = suite.worker(INFERENCE_TIMEOUT_SECONDS="0.5")
    report_id, _ = suite.create()
    assert worker.wait(timeout=20) == 75
    waiting = suite.row(report_id)
    assert waiting["status"] == "proc" and waiting["attempt_count"] == 1
    assert waiting["next_attempt_at"] is not None and waiting["finished_at"] is None
    # This test supervisor restarts only after observing the production exit75.
    replacement = suite.worker(INFERENCE_TIMEOUT_SECONDS="0.5")
    assert replacement.pid != worker.pid
    suite.consistent(report_id, 2)
    assert "worker.retry" in {item["action"] for item in suite.actions(report_id)}
    assert len([call for call in suite.calls() if call["kind"] == "inference"]) == 2


def test_sigkill_recovers_unacknowledged_delivery_after_lease_expiry(runtime):
    suite = runtime
    suite.mode("block")
    worker = suite.worker()
    report_id, _ = suite.create()
    eventually(lambda: any(call["kind"] == "fault" for call in suite.calls()))
    assert suite.row(report_id)["attempt_count"] == 1
    assert suite.redis.hlen("unacked") == 1
    with suite.engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction'")).scalar_one() == 0
    crash_started = time.monotonic()
    worker.kill()
    assert worker.wait(timeout=5) == -9
    suite.worker()
    # No duplicate publish: only Redis visibility restoration can deliver this.
    # A replacement started before the 3s visibility deadline can miss Kombu's
    # initial scan. The installed Redis transport schedules restoration every 10s
    # and QoS scans on every tenth call, so the next effective scan is ~100s.
    # Keep the immediate restart and bound the observation beyond that cadence.
    suite.consistent(report_id, 2, timeout=130)
    (suite.directory / "crash-observation.json").write_text(json.dumps({
        "replacement_pid": suite.processes[-1].pid,
        "killed_pid": worker.pid,
        "recovery_elapsed_seconds": time.monotonic() - crash_started,
        "completion_deadline_seconds": 130,
        "visibility_timeout_seconds": 3,
    }))
    assert "worker.lease_recovered" in {item["action"] for item in suite.actions(report_id)}
    assert len([call for call in suite.calls() if call["kind"] == "inference"]) == 2


def test_concurrent_duplicate_deliveries_do_not_repeat_inference_or_conclusion(runtime):
    suite = runtime
    suite.mode("slow")
    suite.worker()
    suite.worker()
    report_id, _ = suite.create()
    eventually(lambda: any(call["kind"] == "inference" for call in suite.calls()))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: suite.duplicate(report_id), range(8)))
    suite.consistent(report_id, 1)
    time.sleep(4)  # Includes durable active-lease redeliveries scheduled by peer.
    suite.consistent(report_id, 1)
    assert len([call for call in suite.calls() if call["kind"] == "inference"]) == 1
    assert "worker.duplicate" in {item["action"] for item in suite.actions(report_id)}


def test_two_http_processes_share_post_and_get_rate_limits(runtime):
    suite = runtime
    suite.worker()
    reports = [suite.create(index=index % 2)[0] for index in range(10)]
    body = {"image_id": 1, "model": {"pre_diagnosis_version": "v0", "llm_version": "v1"}}
    response = suite.apis[1].post("/api/v1/laudo", json=body)
    assert response.status_code == 429 and 1 <= int(response.headers["Retry-After"]) <= 60
    assert response.json()["code"] == "rate_limit_exceeded"
    for index in range(60):
        response = suite.apis[index % 2].get("/api/v1/laudo/" + reports[0] + "/status")
        assert response.status_code == 200
    response = suite.apis[0].get("/api/v1/laudo/" + reports[0])
    assert response.status_code == 429 and 1 <= int(response.headers["Retry-After"]) <= 60
