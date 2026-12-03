from uuid import uuid4
from src.models.ModelVersionModel import ModelVersionModel


def test_version_model_preserves_identity_and_active_default():
    identity = uuid4()
    model = ModelVersionModel(id=identity, version="modelo á", type="classification")
    assert model.id == identity and model.version == "modelo á" and model.is_active is True
