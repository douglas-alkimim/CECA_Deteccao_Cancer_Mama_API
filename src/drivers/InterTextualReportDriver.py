from abc import ABC, abstractmethod

from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


class InterTextualReportDriver(ABC):
    """Consumes only the closed textual allowlist; never enrich input from sources.

    v1 is local-template only. Providers export v2 via dto.toProviderDict(),
    validate strict content plus output policy, and supply their own provenance.
    """

    @abstractmethod
    def generateReport(
        self, dto: GenerateTextualReportDriverDTO
    ) -> TextualReportDriverDTO: ...
