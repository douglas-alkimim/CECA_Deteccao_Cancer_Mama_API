import json

import pytest
from pydantic import ValidationError

from src.dto.TextualReportContentDriverDTO import TextualReportContentDriverDTO


def test_parses_exact_provider_schema():
    dto = TextualReportContentDriverDTO.fromJson(json.dumps({"summary": "Dados sintéticos.", "heatmap_description": None, "limitations": ["Não recebeu imagem."]}))
    assert dto.summary == "Dados sintéticos."
    assert dto.heatmap_description is None


@pytest.mark.parametrize("body", ["", "{", "[]", '{"summary":"A","limitations":["B"]}', '{"summary":" ","heatmap_description":null,"limitations":["B"]}'])
def test_rejects_empty_malformed_and_incomplete_responses(body):
    with pytest.raises((ValueError, ValidationError)):
        TextualReportContentDriverDTO.fromJson(body)


@pytest.mark.parametrize("field,value", [("summary", "x" * 4001), ("heatmap_description", "x" * 2001), ("limitations", []), ("limitations", ["x"] * 11), ("limitations", ["x" * 1001]), ("classification", "other"), ("provider_effective", "gemini")])
def test_rejects_extra_fields_wrong_types_and_limits(field, value):
    body = {"summary": "A", "heatmap_description": None, "limitations": ["B"], field: value}
    with pytest.raises(ValidationError):
        TextualReportContentDriverDTO.fromJson(json.dumps(body))


def test_transport_limit_counts_utf8_bytes_before_json_parsing():
    with pytest.raises(ValueError, match="transport limit"):
        TextualReportContentDriverDTO.fromJson("é" * 16385)
