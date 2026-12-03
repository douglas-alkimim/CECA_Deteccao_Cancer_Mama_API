"""Synthetic cross-boundary checks; no external provider or real credentials."""
import json
from copy import deepcopy
from unittest.mock import MagicMock

import pytest

from src.drivers.ImpleLoadedTextualReportRegistryDriver import ImpleLoadedTextualReportRegistryDriver
from src.drivers.ImpleOllamaTextualReportDriver import ImpleOllamaTextualReportDriver
from src.drivers.ImpleGeminiTextualReportDriver import ImpleGeminiTextualReportDriver
from src.services.GenerateHistopathologyTextService import GenerateHistopathologyTextService
from test.services.processing_fixtures import reportRow, predictionResult
from test.drivers.test_ImpleTemplateTextualReportDriver import contractServer
from test.drivers.test_ImpleOllamaTextualReportDriver import ollamaReply
from test.drivers.test_ImpleGeminiTextualReportDriver import geminiReply
from test.drivers.test_ImpleCodexTextualReportDriver import (
    MODULE, _SimulatedProcess, asJsonl, configuredDriver, eventStream, transportSimulation,
)


def sensitiveInput(driver):
    registry = ImpleLoadedTextualReportRegistryDriver({'v2': driver})
    row, prediction = reportRow(), predictionResult()
    row.payload.update(input_image_base64='IMAGE_SENTINEL', pixels='PIXEL_SENTINEL',
                       image_url='https://example.invalid/URL_SENTINEL', path='C:/PATH_SENTINEL')
    row.patient_context = {'patient': 'CONTEXT_SENTINEL', 'secret': 'SECRET_SENTINEL'}
    row.model_snapshot['textual_config'] = registry.getTextualSnapshot('v2')
    prediction.metadata = {'pixels': 'PIXEL_SENTINEL', 'url': 'URL_SENTINEL', 'secret': 'SECRET_SENTINEL'}
    prediction.input_image_base64 = 'IMAGE_SENTINEL'
    prediction.heatmap_base64 = 'HEATMAP_SENTINEL'
    return GenerateHistopathologyTextService(registry), row, prediction


def assertPrivateAbsent(value, row):
    serialized = json.dumps(value, ensure_ascii=False, default=str)
    for marker in ('IMAGE_SENTINEL', 'HEATMAP_SENTINEL', 'PIXEL_SENTINEL', 'URL_SENTINEL',
                   'PATH_SENTINEL', 'CONTEXT_SENTINEL', 'SECRET_SENTINEL', 'PRIVATE_',
                   str(row.id), row.owner_id, str(row.attempt_id)):
        assert marker not in serialized


@pytest.mark.parametrize('provider,fail', [('ollama', False), ('ollama', True), ('gemini', False), ('gemini', True)])
def testServiceToHttpProviderAndFallbackAreTextOnly(provider, fail, caplog):
    reply = (ollamaReply() if provider == 'ollama' else geminiReply()) if not fail else b'SECRET_SENTINEL'
    with contractServer(reply, status=500 if fail else 200) as (url, captured):
        driver = (ImpleOllamaTextualReportDriver(url, 'synthetic-model') if provider == 'ollama'
                  else ImpleGeminiTextualReportDriver('synthetic-model', 'synthetic-key', base_url=url))
        service, row, prediction = sensitiveInput(driver)
        result = service.generateText(row, prediction)
    assert len(captured) == 1
    request = captured[0]['body']
    text = request['messages'][1]['content'] if provider == 'ollama' else request['contents'][0]['parts'][0]['text']
    payload = json.loads(text)
    assert set(payload) == {'classification', 'classes', 'class_scores', 'heatmap_features', 'llm_version', 'prompt_version'}
    assert all(set(item) == {'id', 'label', 'binary'} for item in payload['classes'])
    assertPrivateAbsent(request, row)
    assertPrivateAbsent(result.toDict(), row)
    assertPrivateAbsent(caplog.text, row)
    assert result.report_generation.provider_requested == provider
    assert result.report_generation.provider_effective == ('template' if fail else provider)
    assert result.report_generation.fallback is fail
    assert result.report_generation.llm_version == result.report_generation.prompt_version == 'v2'
    assert 'synthetic-key' not in json.dumps(request) + caplog.text + json.dumps(result.toDict())


@pytest.mark.parametrize('tool_event', [False, True])
def testServiceToCodexAndObservedToolFallback(transportSimulation, monkeypatch, tool_event, caplog):
    calls, roots = transportSimulation
    if tool_event:
        original = MODULE.subprocess.Popen
        def withTool(*args, **kwargs):
            process = original(*args, **kwargs)
            events = eventStream()
            events.insert(2, {'type': 'item.started', 'item': {'id': 'synthetic', 'type': 'command_execution'}})
            process.stdout = _SimulatedProcess(stdout=asJsonl(events)).stdout
            return process
        monkeypatch.setattr(MODULE.subprocess, 'Popen', withTool)
    driver = configuredDriver()
    service, row, prediction = sensitiveInput(driver)
    result = service.generateText(row, prediction)
    command, kwargs = calls[0]
    payload = json.loads(kwargs['input'])
    assert set(payload) == {'classification', 'classes', 'class_scores', 'heatmap_features', 'llm_version', 'prompt_version'}
    assertPrivateAbsent(payload, row)
    assertPrivateAbsent(result.toDict(), row)
    assertPrivateAbsent(caplog.text, row)
    assert command[1:4] == ['exec', '--model', 'gpt-5.6-luna'] and command[-1] == '-'
    assert any('model_reasoning_effort="low"' in str(arg) for arg in command)
    assert kwargs.get('shell', False) is False
    assert all(not root.exists() for root in roots)
    assert result.report_generation.provider_effective == ('template' if tool_event else 'codex')
    assert result.report_generation.fallback is tool_event
    if tool_event:
        assert result.report_generation.fallback_reason == 'codex_tool_event'
    assert 'synthetic-api-key' not in json.dumps(command) + kwargs['input'] + caplog.text + json.dumps(result.toDict())

@pytest.mark.parametrize('field,value', [('llm_version', 'v9'), ('prompt_version', 'v9'), ('config_hash', 'f' * 64)])
def testChangedFrozenVersionOrHashNeverReachesProvider(field, value, caplog):
    with contractServer(ollamaReply()) as (url, captured):
        service, row, prediction = sensitiveInput(ImpleOllamaTextualReportDriver(url, 'synthetic-model'))
        if field == 'llm_version':
            row.model_versions[field] = value
        else:
            row.model_snapshot['textual_config'][field] = value
        from src.errors.DomainValidationError import DomainValidationError
        with pytest.raises(DomainValidationError) as error:
            service.generateText(row, prediction)
    assert error.value.code == 'model_snapshot_mismatch'
    assert captured == []
    assertPrivateAbsent(str(error.value) + caplog.text, row)
