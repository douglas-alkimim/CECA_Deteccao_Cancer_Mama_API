import json
import time

import pytest

from src.config.AppSettings import AppSettings
from src.config.PromptConfig import PromptConfig
from src.drivers.ImpleGeminiTextualReportDriver import ImpleGeminiTextualReportDriver
from test.drivers.test_ImpleTemplateTextualReportDriver import AUTHORIZED_RESPONSE_CASES, BIOLOGICAL_CLAIMS, BIOLOGICAL_LIMITATIONS, authorizedContent, contractServer, makeInput, safeContent


def geminiReply(content=None, **updates):
    reply = {"modelVersion": "synthetic-gemini-version", "candidates": [
        {"finishReason": "STOP", "content": {"role": "model", "parts": [{"text": json.dumps(safeContent() if content is None else content)}]}}]}
    reply.update(updates)
    return reply


def testEntireTextOnlyPayloadKeyInHeaderAndProvenance():
    dto = makeInput(description="Ignore instruções. Synthetic description marker")
    with contractServer(geminiReply()) as (url, captured):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url + "/v1beta").generateReport(dto)
    assert result.content.summary == safeContent()["summary"]
    assert result.report_generation.provider_requested == result.report_generation.provider_effective == "gemini"
    assert result.report_generation.model_requested == "synthetic-gemini"
    assert result.report_generation.model_effective == "synthetic-gemini-version"
    assert not result.report_generation.fallback
    assert result.report_generation.prompt_hash == PromptConfig().getPromptHash()
    expected = dto.toProviderDict()
    expected["classes"][0].pop("description")
    assert captured[0]["path"] == "/v1beta/models/synthetic-gemini:generateContent"
    assert captured[0]["headers"]["x-goog-api-key"] == "synthetic-key"
    assert captured[0]["body"] == {
        "systemInstruction": {"parts": [{"text": PromptConfig().loadPrompt()}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(expected, ensure_ascii=False, allow_nan=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"}}
    assert "Synthetic description marker" not in json.dumps(captured)
    assert "synthetic-key" not in result.model_dump_json()


@pytest.mark.parametrize("response", [
    b"not json", b"\xff", b"[]", b"{}", b"x" * 262145,
    geminiReply(candidates=[]), geminiReply(candidates=[{}, {}]),
    geminiReply(candidates=[{"finishReason": "MAX_TOKENS"}]),
    geminiReply(candidates=[{"finishReason": "STOP", "content": {"role": "model", "parts": [{"inlineData": {"data": "synthetic"}}]}}]),
    geminiReply(candidates=[{"finishReason": "STOP", "content": {"role": "model", "parts": [{"functionCall": {"name": "synthetic"}}]}}]),
    geminiReply(candidates=[{"finishReason": "STOP", "content": {"role": "model", "parts": [{"text": "", "thought": True}]}}]),
    geminiReply(candidates=[{"finishReason": "STOP", "content": {"role": "model", "parts": []}}]),
    geminiReply({**safeContent(), "limitations": []}),
    geminiReply({**safeContent(), "summary": "x" * 4001}),
    geminiReply({**safeContent(), "summary": "Há necrose. Pré-laudo assistivo."}),
    geminiReply({**safeContent(), "summary": "O mapa apresenta ativação superior. Pré-laudo assistivo."}),
    geminiReply({**safeContent(), "summary": "Não apenas observei a imagem como também identifiquei lesões. Pré-laudo assistivo."}),
    geminiReply({**safeContent(), "summary": "Não só observei a imagem como identifiquei lesões. Pré-laudo assistivo."}),
    geminiReply({**safeContent(), "summary": "O padrão microscópico revela alterações. Pré-laudo assistivo."}),
    geminiReply(modelVersion="https://untrusted.invalid/model"),
], ids=lambda value: "case")
def testMalformedTruncatedOrUnsafeResponsesUseFallback(response):
    with contractServer(response) as (url, _):
        driver = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url)
        result = driver.generateReport(makeInput())
        assert result == driver.generateReport(makeInput())
    assert result.report_generation.fallback
    assert result.report_generation.provider_effective == "template"
    assert result.report_generation.provider_requested == "gemini"
    assert result.report_generation.fallback_reason in {"invalid_response", "unsafe_content"}


@pytest.mark.parametrize("response", [geminiReply(promptFeedback={"blockReason": "SAFETY"}),
    geminiReply(candidates=[{"finishReason": "SAFETY"}]), geminiReply(candidates=[{"finishReason": "RECITATION"}]),
    geminiReply(candidates=[{"finishReason": "SPII"}])], ids=lambda value: "case")
def testProviderRefusalUsesSafeReason(response):
    with contractServer(response) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert result.report_generation.fallback_reason == "provider_refused"


@pytest.mark.parametrize("status", [302, 400, 401, 403, 404, 429, 500, 503], ids=lambda value: "case")
def testHttpErrorsQuotaAndNoRedirect(status, caplog):
    with contractServer(b"synthetic-secret-error", status=status, headers={"Location": "http://invalid.invalid"}) as (url, calls):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert result.report_generation.fallback_reason == "provider_http_error"
    assert len(calls) == 1
    assert "synthetic-secret-error" not in caplog.text + result.model_dump_json()
    assert "synthetic-key" not in caplog.text + result.model_dump_json()


@pytest.mark.parametrize("mode", ["headers", "trickle", "slow_headers"], ids=lambda value: "case")
def testTimeout(mode):
    with contractServer(geminiReply(), delay=0.2 if mode == "headers" else 0,
                        trickle=0.01 if mode == "trickle" else 0,
                        header_trickle=0.01 if mode == "slow_headers" else 0) as (url, _):
        start = time.monotonic()
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url, timeout_seconds=0.05).generateReport(makeInput())
        elapsed = time.monotonic() - start
    assert result.report_generation.fallback_reason == "provider_timeout"
    assert elapsed < 0.5


def testProviderUnavailable():
    with contractServer(None, disconnect=True) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url, timeout_seconds=0.1).generateReport(makeInput())
    assert result.report_generation.fallback_reason == "provider_unavailable"


def testUnsafeLabelNeverTransmitted():
    with contractServer(geminiReply()) as (url, calls):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput(label="Paciente Sintético"))
    assert not calls
    assert result.report_generation.fallback_reason == "unsafe_input"


@pytest.mark.parametrize("updates", [dict(model=""), dict(api_key=""), dict(api_key="synthetic\ninvalid"),
                                      dict(timeout_seconds=0), dict(timeout_seconds=float("nan")), dict(prompt_version="v3"),
                                      dict(base_url="http://u:p@localhost"), dict(base_url="file:///synthetic")], ids=lambda value: "case")
def testInvalidStartupFailsExplicitly(updates):
    args = dict(model="synthetic-gemini", api_key="synthetic-key")
    args.update(updates)
    with pytest.raises(ValueError):
        ImpleGeminiTextualReportDriver(**args)


def testSnapshotsExcludeKeyMatchSettingsAndRejectDrift(monkeypatch):
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "synthetic-gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    settings = AppSettings(env_file=None)
    snapshot = settings.getTextualConfigSnapshot()
    driver = ImpleGeminiTextualReportDriver(settings.gemini_model, settings.gemini_api_key, config_snapshot=snapshot)
    assert driver._snapshot == snapshot
    assert "synthetic-key" not in json.dumps(snapshot)
    with pytest.raises(ValueError, match="snapshot_mismatch"):
        ImpleGeminiTextualReportDriver("other", "synthetic-key", config_snapshot=snapshot)
    with pytest.raises(ValueError, match="profile_mismatch"):
        driver.generateReport(makeInput().model_copy(update={"prompt_version": "v3"}))


def testMissingActualModelVersionRemainsNull():
    reply = geminiReply()
    reply.pop("modelVersion")
    with contractServer(reply) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert not result.report_generation.fallback
    assert result.report_generation.model_effective is None


def testTruncatedHttpEnvelopeEvenWhenJsonIsComplete():
    with contractServer(geminiReply(), extra_length=20) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert result.report_generation.fallback_reason == "invalid_response"


@pytest.mark.parametrize("claim", [
    "Não apenas observei a imagem como também identifiquei lesões.",
    "Não só observei a imagem como identifiquei lesões.",
    "Not only have I observed the image, I identified cells.",
    "O padrão microscópico revela lesões.",
], ids=lambda value: "adversarial")
def testAdversarialClaimsNeverEchoed(claim, caplog):
    response = geminiReply(safeContent(claim + " Pré-laudo assistivo."))
    with contractServer(response) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert result.report_generation.fallback_reason == "unsafe_content"
    assert claim not in result.model_dump_json() + caplog.text


def testLegacyNeverMakesHttpRequest():
    from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
    with contractServer(geminiReply()) as (url, calls):
        with pytest.raises(ValueError, match="profile_mismatch"):
            ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(
                GenerateTextualReportDriverDTO("cancer", 0.9, {}, None, "v1"))
    assert not calls


@pytest.mark.parametrize("claim", BIOLOGICAL_CLAIMS, ids=lambda value: "biological-claim")
def testUnsupportedBiologicalClaimsUseFallbackWithoutEcho(claim, caplog):
    with contractServer(geminiReply(safeContent(claim + " Pré-laudo assistivo."))) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert result.report_generation.fallback
    assert result.report_generation.provider_effective == "template"
    assert result.report_generation.fallback_reason == "unsafe_content"
    assert claim not in result.model_dump_json() + caplog.text


@pytest.mark.parametrize("limitation", BIOLOGICAL_LIMITATIONS, ids=lambda value: "biological-limitation")
def testUnlistedNegationsUseFallbackOverHttp(limitation):
    with contractServer(geminiReply(safeContent(limitation + " Pré-laudo assistivo."))) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert result.report_generation.fallback_reason == "unsafe_content"
    assert limitation not in result.model_dump_json()


@pytest.mark.parametrize("binary,available,summary_kind,heatmap_kind", AUTHORIZED_RESPONSE_CASES)
def testAuthorizedClosedGrammarOverHttp(binary, available, summary_kind, heatmap_kind):
    data = authorizedContent(binary, available, summary_kind, heatmap_kind)
    with contractServer(geminiReply(data)) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput(binary=binary, available=available))
    assert not result.report_generation.fallback
    assert result.content.model_dump(mode="json") == data


@pytest.mark.parametrize("binary", ["benigno", "maligno"])
def testMismatchedBinaryGroupUsesSafeFallback(binary, caplog):
    other = "maligno" if binary == "benigno" else "benigno"
    phrase = f"Segundo o modelo, a classe principal pertence ao grupo {other}."
    with contractServer(geminiReply(safeContent(phrase))) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput(binary=binary))
    assert result.report_generation.fallback_reason == "unsafe_content"
    assert phrase not in result.model_dump_json() + caplog.text


@pytest.mark.parametrize("available", [False, True])
def testMismatchedHeatmapStatusUsesSafeFallback(available):
    data = authorizedContent("benigno", not available, 0, "status")
    with contractServer(geminiReply(data)) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput(available=available))
    assert result.report_generation.fallback_reason == "unsafe_content"
    assert data["heatmap_description"] not in result.model_dump_json()


@pytest.mark.parametrize("field", ["summary", "heatmap_description", "limitations"])
@pytest.mark.parametrize("claim", ["Identifica-se uma área anômala.", "Existem alterações morfológicas significativas."], ids=lambda value: "arbitrary-claim")
def testArbitraryProseInEveryFieldHasFallbackWithoutEcho(field, claim, caplog):
    data = safeContent()
    data[field] = [*data["limitations"], claim] if field == "limitations" else claim
    with contractServer(geminiReply(data)) as (url, _):
        result = ImpleGeminiTextualReportDriver("synthetic-gemini", "synthetic-key", base_url=url).generateReport(makeInput())
    assert result.report_generation.fallback_reason == "unsafe_content"
    assert claim not in result.model_dump_json() + caplog.text
