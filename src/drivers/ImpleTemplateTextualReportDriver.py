"""Deterministic template and boundary checks shared by text adapters.

Descriptions are omitted: there is no explicit outbound authorization policy.
Only whole phrases from the specified closed output grammar are accepted.
This verifies membership, not clinical validity or PII anonymization.
"""
import hashlib
import http.client
import json
import math
import re
import socket
import threading
import unicodedata
import time
from urllib.parse import urlsplit

from src.config.PromptConfig import PromptConfig
from src.drivers.InterTextualReportDriver import InterTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO
from src.dto.TextualReportContentDriverDTO import TextualReportContentDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


class ImpleTemplateTextualReportDriver(InterTextualReportDriver):
    _LEGACY_TEMPLATE = (
        "Laudo histopatológico automatizado (não substitui avaliação profissional).\n"
        "Classificação: {classification}\nConfiança: {confidence:.3f}\nVersão LLM: {llm_version}\n"
    )
    @staticmethod
    def validateEndpoint(base_url: str) -> str:
        if not isinstance(base_url, str):
            raise ValueError("invalid_textual_configuration")
        try:
            parsed = urlsplit(base_url)
            valid = (parsed.scheme in {"http", "https"} and parsed.hostname
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not any(c.isspace() or ord(c) < 32 for c in base_url))
            parsed.port
        except (ValueError, TypeError):
            valid = False
        if not valid:
            raise ValueError("invalid_textual_configuration")
        return base_url.rstrip("/")

    @staticmethod
    def postJson(url: str, payload: dict, headers: dict, timeout_seconds: float) -> dict:
        """No proxies, redirect following, retries, tools or implicit file reads.

        Bound the HTTP envelope to 256 KiB (JSON escaping/metadata overhead).
        Bound the actual textual content separately to the canonical 32 KiB.
        read1 and a monotonic deadline also bound a slow trickle response.
        """
        parsed = urlsplit(url)
        connection_type = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
        connection = connection_type(parsed.hostname, parsed.port, timeout=timeout_seconds)
        deadline = time.monotonic() + timeout_seconds
        try:
            connection.request("POST", parsed.path, body=json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                               headers={"Content-Type": "application/json", "Accept": "application/json", **headers})
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError()
            connection.sock.settimeout(remaining)
            # socket timeouts measure inactivity, so a peer can otherwise
            # trickle header bytes forever. Interrupt the header read when the
            # same monotonic budget expires, without leaking a reader thread.
            header_socket = connection.sock
            expired = threading.Event()

            def expireHeaders():
                expired.set()
                try:
                    header_socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = threading.Timer(remaining, expireHeaders)
            timer.daemon = True
            timer.start()
            try:
                try:
                    response = connection.getresponse()
                except Exception:
                    if expired.is_set():
                        raise TimeoutError() from None
                    raise
            finally:
                timer.cancel()
                timer.join()
            if expired.is_set() or time.monotonic() >= deadline:
                raise TimeoutError()
            if response.status != 200:
                raise ValueError("provider_http_error")
            if response.getheader("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise ValueError("invalid_response")
            chunks = []
            count = 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                # HTTP/1.0 may detach the socket once headers are parsed.
                sock = connection.sock or getattr(getattr(response.fp, "raw", None), "_sock", None)
                if sock is not None:
                    sock.settimeout(remaining)
                chunk = response.read1(min(4096, 262145 - count))
                if not chunk:
                    break
                count += len(chunk)
                if count > 262144:
                    raise ValueError("invalid_response")
                chunks.append(chunk)
            if response.length not in (None, 0):
                raise ValueError("invalid_response")
            return ImpleTemplateTextualReportDriver.strictJson(b"".join(chunks).decode("utf-8"))
        finally:
            connection.close()

    @staticmethod
    def safeModel(value: str | None) -> str | None:
        if value is not None and (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{0,255}", value)
                                  or "//" in value or ":/" in value or ".." in value):
            raise ValueError("invalid_response")
        return value

    def __init__(self, *, prompt_version: str = "v2", timeout_seconds: float = 30.0) -> None:
        self.prompt_version = prompt_version
        self.prompt = PromptConfig().loadPrompt(prompt_version)
        self.prompt_hash = hashlib.sha256(self.prompt.encode("utf-8")).hexdigest()
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("invalid_textual_configuration")
        self.timeout_seconds = float(timeout_seconds)

    @staticmethod
    def hashConfig(snapshot: dict) -> str:
        return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()

    @staticmethod
    def normalizeText(text: str) -> str:
        return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))

    @staticmethod
    def strictJson(body: str) -> dict:
        def uniquePairs(pairs):
            out = {}
            for key, value in pairs:
                if key in out:
                    raise ValueError("invalid_response")
                out[key] = value
            return out

        def rejectConstant(value):
            raise ValueError("invalid_response")

        value = json.loads(body, object_pairs_hook=uniquePairs, parse_constant=rejectConstant)
        if not isinstance(value, dict):
            raise ValueError("invalid_response")
        return value

    @classmethod
    def providerInput(cls, dto: GenerateTextualReportDriverDTO, prompt_version: str) -> dict:
        if dto.llm_version not in {"v2", "v3"} or dto.prompt_version != prompt_version:
            raise ValueError("textual_profile_mismatch")
        payload = dto.toProviderDict()
        if dto.llm_version == "v2":
            for entry in payload["classes"]:
                entry.pop("description", None)

        def checkStrings(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    checkStrings(key)
                    checkStrings(item)
            elif isinstance(value, list):
                for item in value:
                    checkStrings(item)
            elif isinstance(value, str):
                normalized = cls.normalizeText(value)
                if (re.search(r"https?://|data:|[/\\]|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b[0-9a-f]{8}-[0-9a-f-]{27,}\b", normalized)
                        or re.search(r"\b(paciente|patient|cpf|prontuario|ignore|instructions?|instrucoes|execute|system prompt)\b", normalized)
                        or re.search(r"[A-Za-z0-9+/]{100,}={0,2}", value)
                        or any(ord(c) < 32 for c in value)):
                    raise ValueError("unsafe_input")
        checkStrings(payload)
        return payload

    @classmethod
    def parseContent(cls, body: str, dto: GenerateTextualReportDriverDTO) -> TextualReportContentDriverDTO:
        if not isinstance(body, str) or len(body.encode("utf-8")) > PromptConfig.MAX_RESPONSE_BYTES:
            raise ValueError("invalid_response")
        raw = cls.strictJson(body)
        content = TextualReportContentDriverDTO.fromJson(body)
        # The DTO strips whitespace for general schema compatibility; the closed
        # provider grammar requires the original decoded strings to be exact.
        normalized = ({"clinical_summary": content.clinical_summary}
                      if content.clinical_summary is not None else {
                          "summary": content.summary,
                          "heatmap_description": content.heatmap_description,
                          "limitations": content.limitations,
                      })
        if raw != normalized:
            raise ValueError("unsafe_content")
        cls.validateContent(content, dto)
        return content

    _SUMMARY_OPTIONS = (
        "Pré-laudo assistivo baseado exclusivamente nos resultados numéricos fornecidos.",
        "Resumo assistivo dos resultados numéricos disponibilizados.",
    )
    _REQUIRED_LIMITATIONS = (
        "Não recebi nem inspecionei a imagem ou o mapa.",
        "Este pré-laudo não substitui avaliação profissional.",
    )
    _OPTIONAL_LIMITATIONS = (
        "Scores não são probabilidades clínicas calibradas.",
        "Quadrantes são coordenadas da imagem e não localizações anatômicas.",
    )
    _UNAVAILABLE_HEATMAP = "Indicadores do mapa indisponíveis; não foi realizada análise do mapa."
    _AVAILABLE_HEATMAP = (
        "Indicadores de relevância relativa estão disponíveis; eles não representam área tumoral nem localização anatômica."
    )
    _REGION_LABELS = {
        "upper_left": "superior esquerda", "upper_center": "superior central",
        "upper_right": "superior direita", "center_left": "central esquerda",
        "center": "central", "center_right": "central direita",
        "lower_left": "inferior esquerda", "lower_center": "inferior central",
        "lower_right": "inferior direita",
    }

    @classmethod
    def buildHeatmapDescription(cls, dto: GenerateTextualReportDriverDTO) -> str:
        """Construct the sole numerical production using authoritative .6g values."""
        features = dto.heatmap_features
        if features is None or features.status != "available":
            return cls._UNAVAILABLE_HEATMAP
        fraction = format(features.high_activation_fraction, ".6g")
        threshold = format(features.high_activation_threshold, ".6g")
        return (f"Fração de alta ativação: {fraction}; limiar técnico: {threshold}. "
                "Esses valores são relativos ao mapa e não representam área tumoral ou localização anatômica.")

    @classmethod
    def validateContent(cls, content: TextualReportContentDriverDTO, dto: GenerateTextualReportDriverDTO) -> None:
        """Exact whole-string membership, never an open-ended semantic filter.

        Arbitrary prose/paraphrases are rejected, including genuine negations that
        are outside the contract. Matching the grammar does not validate the
        classifier, establish clinical truth or prove input anonymization.
        """
        if dto.llm_version == "v3":
            if content.clinical_summary != cls.buildClinicalSummary(dto):
                raise ValueError("unsafe_content")
            return
        allowed_summaries = set(cls._SUMMARY_OPTIONS)
        if dto.classification.binary in {"benigno", "maligno"}:
            allowed_summaries.add(
                f"Segundo o modelo, a classe principal pertence ao grupo {dto.classification.binary}."
            )
        if content.summary not in allowed_summaries:
            raise ValueError("unsafe_content")
        allowed_heatmaps = {None, cls.buildHeatmapDescription(dto)}
        if dto.heatmap_features is not None and dto.heatmap_features.status == "available":
            allowed_heatmaps.add(cls._AVAILABLE_HEATMAP)
        if content.heatmap_description not in allowed_heatmaps:
            raise ValueError("unsafe_content")
        limitations = content.limitations
        allowed_limitations = set(cls._REQUIRED_LIMITATIONS + cls._OPTIONAL_LIMITATIONS)
        if (len(limitations) != len(set(limitations))
                or not set(cls._REQUIRED_LIMITATIONS).issubset(limitations)
                or not set(limitations).issubset(allowed_limitations)):
            raise ValueError("unsafe_content")

    @classmethod
    def buildClinicalSummary(cls, dto: GenerateTextualReportDriverDTO) -> str:
        if dto.llm_version != "v3" or dto.route not in {"benigno", "maligno"}:
            raise ValueError("textual_profile_mismatch")
        parts = [
            f"A classificação automatizada favorece {dto.classification.label} ({dto.classification.id}), "
            f"no grupo {dto.route}, como hipótese assistiva sujeita à validação histopatológica pelo médico responsável."
        ]
        for label, features in (
            ("mapa binário", dto.binary_heatmap_features),
            ("mapa do subtipo", dto.heatmap_features),
        ):
            if features is None or features.status != "available":
                continue
            region = cls._REGION_LABELS.get(features.dominant_region)
            if region is None:
                raise ValueError("textual_profile_mismatch")
            parts.append(
                f"No {label}, observa-se maior relevância relativa na região {region}; "
                "esse indicador não representa tumor, lesão ou localização anatômica."
            )
        return " ".join(parts)

    def generateFallback(self, dto: GenerateTextualReportDriverDTO, *, provider_requested: str,
                         model_requested: str | None, prompt_hash: str, config_hash: str,
                         reason: str) -> TextualReportDriverDTO:
        result = self.generateReport(dto)
        return TextualReportDriverDTO(content=result.content, report_generation=ReportGenerationDriverDTO(
            llm_version=dto.llm_version, prompt_version=self.prompt_version,
            provider_requested=provider_requested, provider_effective="template", fallback=True,
            prompt_hash=prompt_hash, config_hash=config_hash, model_requested=model_requested,
            model_effective=f"template-{dto.llm_version}", fallback_reason=reason))

    def generateReport(self, dto: GenerateTextualReportDriverDTO) -> TextualReportDriverDTO:
        if dto.llm_version == "v1":
            text = self._LEGACY_TEMPLATE.format(classification=dto.classification.id,
                                                 confidence=dto.confidence, llm_version=dto.llm_version)
            prompt_hash = hashlib.sha256(self._LEGACY_TEMPLATE.encode("utf-8")).hexdigest()
            snapshot = dict(prompt_version="v1", prompt_hash=prompt_hash, provider_requested="template", model_requested="template-v1")
            return TextualReportDriverDTO(report_text=text, report_generation=ReportGenerationDriverDTO(
                llm_version="v1", prompt_version="v1", provider_requested="template",
                provider_effective="template", fallback=False, model_requested="template-v1", model_effective="template-v1",
                prompt_hash=prompt_hash, config_hash=self.hashConfig(snapshot)))
        if dto.llm_version not in {"v2", "v3"} or dto.prompt_version != self.prompt_version:
            raise ValueError("textual_profile_mismatch")
        dto.toProviderDict()
        if dto.llm_version == "v3":
            content = TextualReportContentDriverDTO(clinical_summary=self.buildClinicalSummary(dto))
        else:
            content = TextualReportContentDriverDTO(
                summary=self._SUMMARY_OPTIONS[0],
                heatmap_description=self.buildHeatmapDescription(dto),
                limitations=list(self._REQUIRED_LIMITATIONS + self._OPTIONAL_LIMITATIONS))
        self.validateContent(content, dto)
        snapshot = dict(prompt_version=self.prompt_version, prompt_hash=self.prompt_hash,
                        provider_requested="template", timeout_seconds=self.timeout_seconds, model_requested=None)
        return TextualReportDriverDTO(content=content, report_generation=ReportGenerationDriverDTO(
            llm_version=dto.llm_version, prompt_version=self.prompt_version, provider_requested="template",
            provider_effective="template", fallback=False, prompt_hash=self.prompt_hash,
            config_hash=self.hashConfig(snapshot), model_effective=f"template-{dto.llm_version}"))
