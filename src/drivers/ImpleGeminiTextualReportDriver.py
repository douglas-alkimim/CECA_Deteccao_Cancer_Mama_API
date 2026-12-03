import http.client
import json
from urllib.parse import quote
from urllib.parse import urlsplit

from src.drivers.InterTextualReportDriver import InterTextualReportDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


class ImpleGeminiTextualReportDriver(InterTextualReportDriver):
    def __init__(self, model: str, api_key: str, *, timeout_seconds: float = 30.0,
                 prompt_version: str = "v2", base_url: str = "https://generativelanguage.googleapis.com/v1beta",
                 config_snapshot: dict | None = None) -> None:
        if prompt_version != "v2":
            raise ValueError("invalid_textual_configuration")
        self._template = ImpleTemplateTextualReportDriver(prompt_version=prompt_version, timeout_seconds=timeout_seconds)
        self._base_url = self._template.validateEndpoint(base_url)
        parsed = urlsplit(self._base_url)
        if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("invalid_textual_configuration")
        if not isinstance(api_key, str) or not api_key.strip() or any(c.isspace() or ord(c) < 32 for c in api_key):
            raise ValueError("invalid_textual_configuration")
        self._api_key = api_key
        try:
            self._model = self._template.safeModel(model)
            if not self._model or "/" in self._model:
                raise ValueError()
        except ValueError:
            raise ValueError("invalid_textual_configuration") from None
        self._snapshot = dict(prompt_version=prompt_version, prompt_hash=self._template.prompt_hash,
                              provider_requested="gemini", timeout_seconds=float(timeout_seconds), model_requested=model)
        if base_url != "https://generativelanguage.googleapis.com/v1beta":
            self._snapshot["base_url"] = base_url
        self._snapshot["config_hash"] = self._template.hashConfig(self._snapshot)
        if config_snapshot is not None and config_snapshot != self._snapshot:
            raise ValueError("textual_config_snapshot_mismatch")

    def generateReport(self, dto: GenerateTextualReportDriverDTO) -> TextualReportDriverDTO:
        if dto.llm_version != "v2" or dto.prompt_version != self._template.prompt_version:
            raise ValueError("textual_profile_mismatch")
        reason = "invalid_response"
        try:
            data = self._template.providerInput(dto, self._template.prompt_version)
            payload = {"systemInstruction": {"parts": [{"text": self._template.prompt}]},
                       "contents": [{"role": "user", "parts": [{"text": json.dumps(data, ensure_ascii=False, allow_nan=False)}]}],
                       "generationConfig": {"responseMimeType": "application/json"}}
            response = self._template.postJson(self._base_url + "/models/" + quote(self._model, safe="") + ":generateContent",
                payload, {"x-goog-api-key": self._api_key}, self._template.timeout_seconds)
            feedback = response.get("promptFeedback", {})
            if not isinstance(feedback, dict) or feedback.get("blockReason"):
                raise ValueError("provider_refused")
            candidates = response.get("candidates")
            if not isinstance(candidates, list) or len(candidates) != 1 or not isinstance(candidates[0], dict):
                raise ValueError("invalid_response")
            candidate = candidates[0]
            if candidate.get("finishReason") in {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}:
                raise ValueError("provider_refused")
            if candidate.get("finishReason") != "STOP":
                raise ValueError("invalid_response")
            message = candidate.get("content")
            if not isinstance(message, dict) or message.get("role") != "model":
                raise ValueError("invalid_response")
            parts = message.get("parts")
            if not isinstance(parts, list) or not parts or any(not isinstance(part, dict) or set(part) != {"text"} or not isinstance(part["text"], str) for part in parts):
                raise ValueError("invalid_response")
            content = self._template.parseContent("".join(part["text"] for part in parts), dto)
            model_effective = self._template.safeModel(response.get("modelVersion"))
            return TextualReportDriverDTO(content=content, report_generation=ReportGenerationDriverDTO(
                llm_version="v2", prompt_version=self._template.prompt_version, provider_requested="gemini",
                provider_effective="gemini", fallback=False, prompt_hash=self._template.prompt_hash,
                config_hash=self._snapshot["config_hash"], model_requested=self._model, model_effective=model_effective))
        except TimeoutError:
            reason = "provider_timeout"
        except (OSError, http.client.HTTPException):
            reason = "provider_unavailable"
        except (ValueError, TypeError, KeyError, RecursionError):
            import sys
            error = sys.exception()
            safe_reasons = {"unsafe_input", "unsafe_content", "provider_http_error", "provider_refused"}
            reason = str(error) if str(error) in safe_reasons else "invalid_response"
        return self._template.generateFallback(dto, provider_requested="gemini", model_requested=self._model,
            prompt_hash=self._template.prompt_hash, config_hash=self._snapshot["config_hash"], reason=reason)
