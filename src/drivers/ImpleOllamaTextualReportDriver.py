import http.client
import json

from src.drivers.InterTextualReportDriver import InterTextualReportDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


class ImpleOllamaTextualReportDriver(InterTextualReportDriver):
    def __init__(self, base_url: str, model: str, *, timeout_seconds: float = 30.0,
                 prompt_version: str = "v2", config_snapshot: dict | None = None) -> None:
        if prompt_version != "v2":
            raise ValueError("invalid_textual_configuration")
        self._template = ImpleTemplateTextualReportDriver(prompt_version=prompt_version, timeout_seconds=timeout_seconds)
        self._base_url = self._template.validateEndpoint(base_url)
        try:
            self._model = self._template.safeModel(model)
            if not self._model:
                raise ValueError()
        except ValueError:
            raise ValueError("invalid_textual_configuration") from None
        self._snapshot = dict(prompt_version=prompt_version, prompt_hash=self._template.prompt_hash,
                              provider_requested="ollama", timeout_seconds=float(timeout_seconds),
                              model_requested=model, base_url=base_url)
        self._snapshot["config_hash"] = self._template.hashConfig(self._snapshot)
        if config_snapshot is not None and config_snapshot != self._snapshot:
            raise ValueError("textual_config_snapshot_mismatch")

    def generateReport(self, dto: GenerateTextualReportDriverDTO) -> TextualReportDriverDTO:
        # Profile mismatch is configuration drift, never a runtime fallback.
        if dto.llm_version != "v2" or dto.prompt_version != self._template.prompt_version:
            raise ValueError("textual_profile_mismatch")
        reason = "invalid_response"
        try:
            data = self._template.providerInput(dto, self._template.prompt_version)
            payload = {"model": self._model, "stream": False, "format": "json", "messages": [
                {"role": "system", "content": self._template.prompt},
                {"role": "user", "content": json.dumps(data, ensure_ascii=False, allow_nan=False)}]}
            response = self._template.postJson(self._base_url + "/api/chat", payload, {}, self._template.timeout_seconds)
            message = response.get("message")
            if (response.get("done") is not True or response.get("done_reason", "stop") != "stop"
                    or not isinstance(message, dict) or message.get("role") != "assistant"
                    or any(key in message for key in ("tool_calls", "images"))):
                raise ValueError("invalid_response")
            content = self._template.parseContent(message.get("content"), dto)
            model_effective = self._template.safeModel(response.get("model"))
            return TextualReportDriverDTO(content=content, report_generation=ReportGenerationDriverDTO(
                llm_version="v2", prompt_version=self._template.prompt_version, provider_requested="ollama",
                provider_effective="ollama", fallback=False, prompt_hash=self._template.prompt_hash,
                config_hash=self._snapshot["config_hash"], model_requested=self._model, model_effective=model_effective))
        except TimeoutError:
            reason = "provider_timeout"
        except (OSError, http.client.HTTPException):
            reason = "provider_unavailable"
        except (ValueError, TypeError, KeyError, RecursionError):
            # Never expose the exception, response, endpoint or input.
            import sys
            error = sys.exception()
            safe_reasons = {"unsafe_input", "unsafe_content", "provider_http_error"}
            reason = str(error) if str(error) in safe_reasons else "invalid_response"
        return self._template.generateFallback(dto, provider_requested="ollama", model_requested=self._model,
            prompt_hash=self._template.prompt_hash, config_hash=self._snapshot["config_hash"], reason=reason)
