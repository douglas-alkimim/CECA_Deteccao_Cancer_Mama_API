from abc import ABC, abstractmethod

from src.dto.GeneratePreReportPdfDriverDTO import GeneratePreReportPdfDriverDTO


class InterPreReportPdfDriver(ABC):
    @abstractmethod
    def generatePdf(self, dto: GeneratePreReportPdfDriverDTO) -> bytes: ...
