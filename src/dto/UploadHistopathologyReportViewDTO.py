from dataclasses import dataclass


@dataclass(frozen=True)
class UploadHistopathologyReportViewDTO:
    content: bytes
    content_type: str
    format: str
    llm_version: str
    pre_diagnosis_version: str

