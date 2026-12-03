from dataclasses import dataclass


@dataclass
class CreateHistopathologyReportResponseServiceDTO:
    laudo_id: str
    status: str
    model_versions: dict[str, str]
    format: str
