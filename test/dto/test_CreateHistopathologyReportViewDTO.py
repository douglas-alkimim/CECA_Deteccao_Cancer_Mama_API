from src.dto.CreateHistopathologyReportViewDTO import CreateHistopathologyReportViewDTO


def test_from_dict_parses_model():
    dto = CreateHistopathologyReportViewDTO.fromDict(
        {
            "image_id": 123,
            "model": {"llm_version": "v1", "pre_diagnosis_version": "v0"},
            "format": "default",
        }
    )
    assert dto.image_id == 123
    assert dto.model.llm_version == "v1"
    assert dto.model.pre_diagnosis_version == "v0"
