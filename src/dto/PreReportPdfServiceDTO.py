from dataclasses import dataclass


@dataclass
class PreReportPdfServiceDTO:
    content: bytes
    filename: str
