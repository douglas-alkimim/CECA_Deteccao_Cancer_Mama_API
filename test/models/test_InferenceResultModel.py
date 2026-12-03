from src.models.InferenceResultModel import InferenceResultModel


def test_default_metadata_is_not_shared_between_results():
    first, second = InferenceResultModel(), InferenceResultModel()
    first.metadata["synthetic"] = True
    assert second.metadata == {} and first.created_at is None
