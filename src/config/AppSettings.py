import hashlib
import json
import math
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from src.config.ModelConfigLoader import ModelConfigLoader
from src.config.PromptConfig import PromptConfig


class AppSettings:
    def __init__(self, env_file: str | Path | None = Path(__file__).resolve().parents[2] / ".env") -> None:
        """Read one explicit local .env, then overlay process variables (even empty).

        Pass None to disable file loading. No parent-directory discovery, variable
        interpolation, process-environment mutation, weights load or network access.
        Relative environment paths are resolved from the selected .env directory;
        with no file they are relative to cwd.
        """
        base = Path(env_file).resolve().parent if env_file is not None else Path.cwd()
        file_values = dotenv_values(env_file, interpolate=False) if env_file is not None else {}
        values = {key: value for key, value in file_values.items() if value is not None}
        values.update(os.environ)
        self._values = values
        self._base = base
        self.app_env = values.get("APP_ENV", "development")
        self.database_url = values.get(
            "DATABASE_URL",
            "postgresql://alkimim:alkimim@localhost:5432/alkimim",
        )
        self.redis_url = values.get("REDIS_URL", "redis://localhost:6379/0")
        self.celery_broker_url = values.get(
            "CELERY_BROKER_URL",
            self.redis_url,
        )
        self.auth_dev_token = values.get("AUTH_DEV_TOKEN", "dev-token")
        self.auth_dev_owner_id = values.get(
            "AUTH_DEV_OWNER_ID",
            "11111111-1111-1111-1111-111111111111",
        )
        self.admin_login = values.get("ADMIN_LOGIN", "admin")
        self.admin_password = values.get("ADMIN_PASSWORD", "admin123")
        self.token_pepper = values.get("TOKEN_PEPPER", "change-me-pepper")
        self.portal_enabled = self._boolean(
            "PORTAL_ENABLED", "true" if self.app_env == "development" else "false"
        )
        self.demo_cleanup_enabled = self._boolean("DEMO_CLEANUP_ENABLED", "true")
        self.session_token_pepper = values.get("SESSION_TOKEN_PEPPER", "change-me-session-pepper")
        origins = values.get(
            "PORTAL_TRUSTED_ORIGINS",
            "http://localhost:18000,http://127.0.0.1:18000,http://localhost:8000,http://127.0.0.1:8000",
        )
        self.portal_trusted_origins = tuple(
            item.strip().rstrip("/") for item in origins.split(",") if item.strip()
        )
        self.portal_cookie_secure = self._boolean(
            "PORTAL_COOKIE_SECURE", "false" if self.app_env == "development" else "true"
        )
        self.portal_session_absolute_seconds = self._integer("PORTAL_SESSION_ABSOLUTE_SECONDS", "28800")
        self.portal_session_idle_seconds = self._integer("PORTAL_SESSION_IDLE_SECONDS", "1800")
        self.upload_max_bytes = self._integer("UPLOAD_MAX_BYTES", "20971520")
        self.upload_max_pixels = self._integer("UPLOAD_MAX_PIXELS", "40000000")
        self.upload_max_dimension = self._integer("UPLOAD_MAX_DIMENSION", "12000")
        self.demo_login = values.get("DEMO_LOGIN")
        self.demo_password = values.get("DEMO_PASSWORD")
        if (not self.portal_trusted_origins
                or self.portal_session_idle_seconds > self.portal_session_absolute_seconds):
            raise ValueError("settings: invalid portal session configuration")
        if self.portal_enabled and self.app_env != "development":
            if (self.session_token_pepper == "change-me-session-pepper"
                    or not self.demo_login or not self.demo_password
                    or any(not origin.startswith("https://") for origin in self.portal_trusted_origins)):
                raise ValueError("settings: secure portal configuration required")
        self.log_level = values.get("LOG_LEVEL", "INFO")
        self.model_config_path = self._optionalPath("MODEL_CONFIG_PATH")
        self.model_checkpoint_path = self._optionalPath("MODEL_CHECKPOINT_PATH")
        bundle_root = values.get("MODEL_BUNDLE_ROOT")
        self.model_bundle_root = (self._resolvePath(bundle_root)
                                  if isinstance(bundle_root, str) and bundle_root.strip() else None)
        if "MODEL_CONFIG_PATH" in values and "MODEL_CONFIG_PATHS_JSON" in values:
            raise ValueError("settings: model path selections are mutually exclusive")
        self.model_config_paths = [self.model_config_path] if self.model_config_path else []
        if "MODEL_CONFIG_PATHS_JSON" in values:
            try:
                paths = json.loads(values["MODEL_CONFIG_PATHS_JSON"])
            except (ValueError, TypeError):
                raise ValueError("settings: invalid MODEL_CONFIG_PATHS_JSON") from None
            if not isinstance(paths, list) or not paths or any(not isinstance(p, str) or not p.strip() for p in paths):
                raise ValueError("settings: MODEL_CONFIG_PATHS_JSON must be a nonempty array of paths")
            self.model_config_paths = [self._resolvePath(p) for p in paths]
            if len(set(self.model_config_paths)) != len(self.model_config_paths):
                raise ValueError("settings: duplicate model config path")
        self.heatmap_high_activation_threshold = self._number("HEATMAP_HIGH_ACTIVATION_THRESHOLD", "0.7", minimum=0, maximum=1)
        self.textual_report_driver = values.get("TEXTUAL_REPORT_DRIVER", "template")
        if self.textual_report_driver not in {"template", "ollama", "codex", "gemini", "openai"}:
            raise ValueError("settings: unsupported TEXTUAL_REPORT_DRIVER")
        self.textual_report_timeout_seconds = self._number("TEXTUAL_REPORT_TIMEOUT_SECONDS", "30", positive=True)
        self.inference_timeout_seconds = self._number("INFERENCE_TIMEOUT_SECONDS", "300", positive=True)
        self.worker_heartbeat_ttl_seconds = self._number("WORKER_HEARTBEAT_TTL_SECONDS", "60", positive=True)
        self.textual_report_prompt_version = values.get("TEXTUAL_REPORT_PROMPT_VERSION", "v2")
        if self.textual_report_prompt_version not in PromptConfig.SUPPORTED_VERSIONS:
            raise ValueError("settings: unsupported TEXTUAL_REPORT_PROMPT_VERSION")
        self.ollama_base_url = values.get("OLLAMA_BASE_URL")
        self.ollama_model = values.get("OLLAMA_MODEL")
        self.codex_model = values.get("CODEX_MODEL", "gpt-5.6-luna")
        self.codex_reasoning_effort = values.get("CODEX_REASONING_EFFORT", "low")
        codex_api_key = values.get("CODEX_API_KEY")
        codex_auth_directory = values.get("CODEX_AUTH_DIRECTORY")
        self.codex_api_key = codex_api_key if codex_api_key and codex_api_key.strip() else None
        self.codex_auth_directory = self._resolvePath(codex_auth_directory) if codex_auth_directory and codex_auth_directory.strip() else None
        if self.textual_report_driver == "codex" and self.codex_api_key and self.codex_auth_directory:
            raise ValueError("settings: Codex authentication sources are mutually exclusive")
        self.gemini_model = values.get("GEMINI_MODEL")
        self.gemini_api_key = values.get("GEMINI_API_KEY")
        self.openai_api_key = self._optionalString("OPENAI_API_KEY")
        self.openai_base_url = self._validateUrl(
            values.get("OPENAI_BASE_URL", "https://api.openai.com/v1"), "OPENAI_BASE_URL"
        )
        self.openai_model = self._optionalString("OPENAI_MODEL")
        self.openai_org_id = self._optionalString("OPENAI_ORG_ID")
        self.openai_project_id = self._optionalString("OPENAI_PROJECT_ID")
        self.openai_max_retries = self._nonnegativeInteger("OPENAI_MAX_RETRIES", "2")
        self.openai_max_completion_tokens = self._integer("OPENAI_MAX_COMPLETION_TOKENS", "600")
        self.openai_user_agent = values.get("OPENAI_USER_AGENT", "alkimim-cancer/0.1.0")
        if (not isinstance(self.openai_user_agent, str) or not self.openai_user_agent.strip()
                or len(self.openai_user_agent) > 128
                or any(ord(char) < 32 or ord(char) > 126 for char in self.openai_user_agent)):
            raise ValueError("settings: invalid OPENAI_USER_AGENT")
        self.openai_user_agent = self.openai_user_agent.strip()
        self.openai_session_header_name = self._optionalString("OPENAI_SESSION_HEADER_NAME")
        self.openai_extra_headers = self._openAiHeaders(values.get("OPENAI_EXTRA_HEADERS_JSON", "{}"))
        if self.openai_session_header_name is not None:
            self._validateOpenAiHeaderName(self.openai_session_header_name, dedicated_session=True)
            lowered = self.openai_session_header_name.casefold()
            if lowered in {name.casefold() for name in self.openai_extra_headers}:
                raise ValueError("settings: duplicate OpenAI session header")
        if self.textual_report_driver == "ollama":
            self._required("OLLAMA_BASE_URL")
            self._required("OLLAMA_MODEL")
            try:
                url = urlsplit(self.ollama_base_url)
                valid = (url.scheme in {"http", "https"} and bool(url.hostname)
                         and url.username is None and url.password is None
                         and not any(char.isspace() or ord(char) < 32 for char in self.ollama_base_url))
                url.port
            except ValueError:
                valid = False
            if not valid or url.query or url.fragment:
                raise ValueError("settings: invalid OLLAMA_BASE_URL")
        if self.textual_report_driver == "codex" and (self.codex_model != "gpt-5.6-luna" or self.codex_reasoning_effort != "low"):
            raise ValueError("settings: Codex requires the configured model and effort contract")
        if self.textual_report_driver == "gemini":
            self._required("GEMINI_MODEL")
            self._required("GEMINI_API_KEY")
        if self.textual_report_driver == "openai":
            self._required("OPENAI_API_KEY")
            self._required("OPENAI_MODEL")
            if self.textual_report_prompt_version != "v3":
                raise ValueError("settings: OpenAI provider requires prompt v3")

    def _required(self, key: str) -> str:
        value = self._values.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"settings: {key} required")
        return value

    def _resolvePath(self, value: str) -> str:
        path = Path(value)
        return str((path if path.is_absolute() else self._base / path).resolve())

    def _optionalPath(self, key: str) -> str | None:
        return self._resolvePath(self._required(key)) if key in self._values else None

    def _optionalString(self, key: str) -> str | None:
        value = self._values.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else None

    @staticmethod
    def _validateUrl(value: str, key: str) -> str:
        try:
            parsed = urlsplit(value)
            valid = (isinstance(value, str) and parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not any(char.isspace() or ord(char) < 32 for char in value))
            parsed.port
        except (ValueError, TypeError):
            valid = False
        if not valid:
            raise ValueError(f"settings: invalid {key}")
        return value.rstrip("/")

    @staticmethod
    def _validateOpenAiHeaderName(name: str, *, dedicated_session: bool = False) -> None:
        lowered = name.casefold()
        denied = {"authorization", "content-type", "host", "content-length", "user-agent",
                  "x-request-id", "x-correlation-id", "traceparent", "tracestate"}
        if (not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,128}", name)
                or lowered in denied or lowered.startswith("x-histopathology-")
                or (lowered == "x-opencode-session" and not dedicated_session)):
            raise ValueError("settings: invalid OpenAI header name")

    def _openAiHeaders(self, raw: str) -> dict[str, str]:
        try:
            value = json.loads(raw)
        except (ValueError, TypeError):
            raise ValueError("settings: invalid OPENAI_EXTRA_HEADERS_JSON") from None
        if not isinstance(value, dict) or len(value) > 16:
            raise ValueError("settings: invalid OPENAI_EXTRA_HEADERS_JSON")
        result = {}
        seen = set()
        for name, header_value in value.items():
            if not isinstance(name, str) or not isinstance(header_value, str):
                raise ValueError("settings: invalid OPENAI_EXTRA_HEADERS_JSON")
            self._validateOpenAiHeaderName(name)
            lowered = name.casefold()
            if lowered in seen or not header_value or len(header_value) > 1024 or any(ord(c) < 32 for c in header_value):
                raise ValueError("settings: invalid OPENAI_EXTRA_HEADERS_JSON")
            seen.add(lowered)
            result[name] = header_value
        return result

    def _number(self, key: str, default: str, *, minimum: float | None = None,
                maximum: float | None = None, positive: bool = False) -> float:
        try:
            number = float(self._values.get(key, default))
        except (ValueError, TypeError):
            raise ValueError(f"settings: invalid {key}") from None
        if not math.isfinite(number) or (positive and number <= 0) or (minimum is not None and number < minimum) or (maximum is not None and number > maximum):
            raise ValueError(f"settings: invalid {key}")
        return number

    def _integer(self, key: str, default: str) -> int:
        raw = self._values.get(key, default)
        try:
            value = int(raw)
        except (ValueError, TypeError):
            raise ValueError(f"settings: invalid {key}") from None
        if isinstance(raw, str) and str(value) != raw.strip() or value <= 0:
            raise ValueError(f"settings: invalid {key}")
        return value

    def _nonnegativeInteger(self, key: str, default: str) -> int:
        raw = self._values.get(key, default)
        try:
            value = int(raw)
        except (ValueError, TypeError):
            raise ValueError(f"settings: invalid {key}") from None
        if isinstance(raw, str) and str(value) != raw.strip() or value < 0:
            raise ValueError(f"settings: invalid {key}")
        return value

    def _boolean(self, key: str, default: str) -> bool:
        raw = str(self._values.get(key, default)).strip().lower()
        if raw not in {"true", "false"}:
            raise ValueError(f"settings: invalid {key}")
        return raw == "true"

    def loadModelConfigs(self) -> list[dict]:
        """Parse configured JSONs; an explicit global checkpoint shares the fallback.

        No configured paths means only the legacy registry can be composed. Actual
        weight validation/load and duplicate-version registry policy belong to the
        bootstrap/driver. This function never reads checkpoint bytes.
        """
        loader = ModelConfigLoader()
        return [loader.loadConfig(path, self.model_checkpoint_path) for path in self.model_config_paths]

    def getTextualConfigSnapshot(self) -> dict:
        """Internal snapshot/hash excluding credentials. Do not expose endpoint to API."""
        provider = self.textual_report_driver
        snapshot = {"prompt_version": self.textual_report_prompt_version,
                    "prompt_hash": PromptConfig().getPromptHash(self.textual_report_prompt_version),
                    "provider_requested": provider, "timeout_seconds": self.textual_report_timeout_seconds}
        if provider == "ollama":
            snapshot.update(model_requested=self.ollama_model, base_url=self.ollama_base_url)
        elif provider == "codex":
            snapshot.update(model_requested=self.codex_model, reasoning_effort=self.codex_reasoning_effort)
        elif provider == "gemini":
            snapshot.update(model_requested=self.gemini_model)
        elif provider == "openai":
            snapshot.update(
                model_requested=self.openai_model,
                base_url=self.openai_base_url,
                organization_configured=self.openai_org_id is not None,
                project_configured=self.openai_project_id is not None,
                max_retries=self.openai_max_retries,
                max_completion_tokens=self.openai_max_completion_tokens,
                extra_header_names=sorted(name.casefold() for name in self.openai_extra_headers),
                user_agent=self.openai_user_agent,
                session_header_name=(self.openai_session_header_name.casefold()
                                     if self.openai_session_header_name else None),
            )
        else:
            snapshot.update(model_requested=None)
        snapshot["config_hash"] = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
        return snapshot
