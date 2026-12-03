from dataclasses import asdict
import pytest

from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO


def test_old_constructor_and_snapshot_bound_new_call():
    old = RunInferenceDriverDTO("synthetic/image.png", None, "v0")
    assert old.model_snapshot is None
    new = RunInferenceDriverDTO(image_path="synthetic/image.png", model_version="new-v1", model_snapshot={"checkpoint_hash": "a" * 64})
    assert asdict(new)["model_snapshot"]["checkpoint_hash"] == "a" * 64
    assert new.patient_context is None


def test_inference_never_silently_selects_a_version():
    with pytest.raises(ValueError, match="version is required"):
        RunInferenceDriverDTO(image_path="synthetic/image.png")


def test_accepts_exactly_one_of_path_or_normalized_bytes():
    uploaded = RunInferenceDriverDTO(
        image_path="", image_bytes=b"normalized-image", model_version="new-v1"
    )
    assert uploaded.image_bytes == b"normalized-image"
    with pytest.raises(ValueError, match="Exactly one"):
        RunInferenceDriverDTO(
            image_path="synthetic/image.png", image_bytes=b"image", model_version="new-v1"
        )
    with pytest.raises(ValueError, match="Exactly one"):
        RunInferenceDriverDTO(image_path="", image_bytes=b"", model_version="new-v1")
