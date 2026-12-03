"""Official OpenAI SDK adapter for the closed V3 textual contract."""

from __future__ import annotations

import json
import math
import re
import secrets

from openai import APITimeoutError, OpenAI

from src.config.PromptConfig import PromptConfig
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.drivers.InterTextualReportDriver import InterTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


class ImpleOpenAITextualReportDriver(InterTextualReportDriver):
    """Send only the V3 allowlist and validate one closed clinical paragraph."""

    _HEADER_TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,128}")
    _DENIED_HEADERS = {
        "authorization", "content-type", "host", "content-length", "user-agent",
        "x-request-id", "x-correlation-id", "traceparent", "tracestate",
        "x-opencode-session",
    }

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        max_completion_tokens: int = 600,
        organization: str | None = None,
        project: str | None = None,
        extra_headers: dict[str, str] | None = None,
        user_agent: str = "alkimim-cancer/0.1.0",
        session_header_name: str | None = None,
        prompt_version: str = "v3",
    ) -> None:
        if (not isinstance(api_key, str) or not api_key.strip() or not isinstance(model, str)
                or not model.strip() or prompt_version != "v3"):
            raise ValueError("invalid_textual_configuration")
        if (isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float))
                or not math.isfinite(timeout_seconds) or timeout_seconds <= 0
                or isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0
                or isinstance(max_completion_tokens, bool) or not isinstance(max_completion_tokens, int)
                or max_completion_tokens <= 0):
            raise ValueError("invalid_textual_configuration")
        self.base_url = ImpleTemplateTextualReportDriver.validateEndpoint(base_url)
        self.model = ImpleTemplateTextualReportDriver.safeModel(model)
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = max_retries
        self.max_completion_tokens = max_completion_tokens
        self.extra_headers = self._validateHeaders(extra_headers or {})
        self.user_agent = self._validateUserAgent(user_agent)
        self.session_header_name = self._validateSessionHeader(session_header_name)
        if self.session_header_name is not None and self.session_header_name.casefold() in {
            name.casefold() for name in self.extra_headers
        }:
            raise ValueError("invalid_textual_configuration")
        self.prompt_version = prompt_version
        self.prompt = PromptConfig().loadPrompt(prompt_version)
        self.prompt_hash = PromptConfig().getPromptHash(prompt_version)
        self._template = ImpleTemplateTextualReportDriver(
            prompt_version=prompt_version, timeout_seconds=timeout_seconds
        )
        self._safe_snapshot = {
            "prompt_version": prompt_version,
            "prompt_hash": self.prompt_hash,
            "provider_requested": "openai",
            "timeout_seconds": self.timeout_seconds,
            "model_requested": self.model,
            "base_url": self.base_url,
            "organization_configured": bool(organization and organization.strip()),
            "project_configured": bool(project and project.strip()),
            "max_retries": self.max_retries,
            "max_completion_tokens": self.max_completion_tokens,
            "extra_header_names": sorted(name.casefold() for name in self.extra_headers),
            "user_agent": self.user_agent,
            "session_header_name": self.session_header_name.casefold() if self.session_header_name else None,
        }
        self.config_hash = ImpleTemplateTextualReportDriver.hashConfig(self._safe_snapshot)
        default_headers = {**self.extra_headers, "User-Agent": self.user_agent}
        self._client = OpenAI(
            api_key=api_key,
            base_url=self.base_url,
            organization=organization or None,
            project=project or None,
            timeout=self.timeout_seconds,
            max_retries=self.max_retries,
            default_headers=default_headers,
        )

    @classmethod
    def _validateHeaders(cls, headers: dict[str, str]) -> dict[str, str]:
        if not isinstance(headers, dict) or len(headers) > 16:
            raise ValueError("invalid_textual_configuration")
        result, seen = {}, set()
        for name, value in headers.items():
            lowered = name.casefold() if isinstance(name, str) else ""
            if (not isinstance(name, str) or cls._HEADER_TOKEN.fullmatch(name) is None
                    or lowered in cls._DENIED_HEADERS or lowered.startswith("x-histopathology-")
                    or lowered in seen or not isinstance(value, str) or not value
                    or len(value) > 1024 or any(ord(char) < 32 for char in value)):
                raise ValueError("invalid_textual_configuration")
            seen.add(lowered)
            result[name] = value
        return result

    @staticmethod
    def _validateUserAgent(value: str) -> str:
        if (not isinstance(value, str) or not value.strip() or len(value) > 128
                or any(ord(char) < 32 or ord(char) > 126 for char in value)):
            raise ValueError("invalid_textual_configuration")
        return value.strip()

    @classmethod
    def _validateSessionHeader(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        lowered = value.casefold() if isinstance(value, str) else ""
        denied = cls._DENIED_HEADERS - {"x-opencode-session"}
        if (not isinstance(value, str) or cls._HEADER_TOKEN.fullmatch(value) is None
                or lowered in denied or lowered.startswith("x-histopathology-")):
            raise ValueError("invalid_textual_configuration")
        return value

    def generateReport(self, dto: GenerateTextualReportDriverDTO) -> TextualReportDriverDTO:
        try:
            payload = ImpleTemplateTextualReportDriver.providerInput(dto, self.prompt_version)
            request_headers = None
            if self.session_header_name is not None:
                request_headers = {self.session_header_name: secrets.token_urlsafe(24)}
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.prompt},
                    {"role": "user", "content": json.dumps(
                        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
                    )},
                ],
                response_format={"type": "json_object"},
                max_completion_tokens=self.max_completion_tokens,
                extra_headers=request_headers,
            )
            body = completion.choices[0].message.content
            if not isinstance(body, str):
                raise ValueError("invalid_response")
            content = ImpleTemplateTextualReportDriver.parseContent(body, dto)
            return TextualReportDriverDTO(
                content=content,
                report_generation=ReportGenerationDriverDTO(
                    llm_version="v3",
                    prompt_version=self.prompt_version,
                    provider_requested="openai",
                    provider_effective="openai",
                    fallback=False,
                    prompt_hash=self.prompt_hash,
                    config_hash=self.config_hash,
                    model_requested=self.model,
                    model_effective=self.model,
                ),
            )
        except APITimeoutError:
            reason = "provider_timeout"
        except Exception:
            reason = "provider_error"
        return self._template.generateFallback(
            dto,
            provider_requested="openai",
            model_requested=self.model,
            prompt_hash=self.prompt_hash,
            config_hash=self.config_hash,
            reason=reason,
        )

    def close(self) -> None:
        self._client.close()

    def getTextualSnapshot(self) -> dict:
        return {**self._safe_snapshot, "llm_version": "v3", "config_hash": self.config_hash}
