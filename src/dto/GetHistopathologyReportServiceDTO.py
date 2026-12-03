from dataclasses import dataclass


@dataclass
class GetHistopathologyReportServiceDTO:
    laudo_id: str
    owner_id: str
