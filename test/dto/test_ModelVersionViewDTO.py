from src.dto.ModelVersionViewDTO import ModelVersionViewDTO


def test_model_versions_parse_nested_and_flat_request_shapes():
    expected = ModelVersionViewDTO("v2", "synthetic-v1")

    assert ModelVersionViewDTO.fromDict({"model": expected.toDict()}) == expected
    assert ModelVersionViewDTO.fromDict(expected.toDict()) == expected
    assert expected.toDict() == {"llm_version": "v2", "pre_diagnosis_version": "synthetic-v1"}
