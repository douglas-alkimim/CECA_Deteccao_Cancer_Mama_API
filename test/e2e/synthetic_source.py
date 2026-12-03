"""Synthetic pixels and local Ollama protocol stub; never a real provider."""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
from PIL import Image

from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver


_LOCK = threading.Lock()
_STATE = {"mode": "valid", "calls": {}, "requests": [], "disabled": False}
array = np.random.default_rng(8104).integers(0, 256, (224, 224, 3), dtype=np.uint8)
array[:100, :100] = [220, 60, 100]
buffer = io.BytesIO()
Image.fromarray(array).save(buffer, format="PNG")
PIXELS = buffer.getvalue()


class SyntheticHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def sendBody(self, status, body, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/state":
            with _LOCK:
                body = json.dumps(_STATE).encode()
            self.sendBody(200, body)
            return
        try:
            image_id = int(self.path.strip("/"))
        except ValueError:
            self.sendBody(404, b"{}")
            return
        with _LOCK:
            count = _STATE["calls"].get(str(image_id), 0) + 1
            _STATE["calls"][str(image_id)] = count
            disabled = _STATE["disabled"]
        # One successful creation probe; disappear in the worker, or fail once
        # transiently in the worker before returning actual synthetic pixels.
        status = 404 if image_id == 999 or image_id == 3 and count > 1 else 200
        if disabled or image_id == 4 and count == 2:
            status = 503
        self.sendBody(status, PIXELS if status == 200 else b"{}", "image/png")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/control":
            with _LOCK:
                _STATE.update(body)
            self.sendBody(200, b"{}")
            return
        if self.path != "/api/chat":
            self.sendBody(404, b"{}")
            return
        with _LOCK:
            _STATE["requests"].append(body)
            mode = _STATE["mode"]
        if mode == "error":
            self.sendBody(503, b"{}")
            return
        content = {
            "summary": ImpleTemplateTextualReportDriver._SUMMARY_OPTIONS[0],
            "heatmap_description": None,
            "limitations": list(ImpleTemplateTextualReportDriver._REQUIRED_LIMITATIONS),
        }
        if mode == "invalid":
            content["summary"] = "Diagnóstico definitivo: câncer confirmado por inspeção visual."
        self.sendBody(200, json.dumps({"done": True, "model": "local-stub-v1", "message": {
            "role": "assistant", "content": json.dumps(content, ensure_ascii=False)}}).encode())


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 4500), SyntheticHandler).serve_forever()
