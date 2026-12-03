from dataclasses import asdict

from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO


def test_version_lookup_preserves_version_and_binding_type():
    dto = ModelVersionExistsDriverDTO("synthetic-v1", "classification")

    assert asdict(dto) == {"version": "synthetic-v1", "type": "classification"}
