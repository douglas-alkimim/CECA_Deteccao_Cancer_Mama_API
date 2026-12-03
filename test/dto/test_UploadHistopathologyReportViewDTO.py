from src.dto.UploadHistopathologyReportViewDTO import UploadHistopathologyReportViewDTO


def test_preserves_upload_form_fields():
    dto = UploadHistopathologyReportViewDTO(b"source", "image/png", "default", "v2", "v3")

    assert (dto.format, dto.llm_version, dto.pre_diagnosis_version) == ("default", "v2", "v3")
