"""Build a fresh closed allowlist and compose text from authoritative results."""
from src.drivers.InterTextualReportRegistryDriver import InterTextualReportRegistryDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO
from src.errors.DomainValidationError import DomainValidationError


class GenerateHistopathologyTextService:
    def __init__(self, textual_registry: InterTextualReportRegistryDriver) -> None:
        self._textual_registry = textual_registry

    def generateText(self, row: HistopathologyReportRepositoryResultDTO,
                     prediction: PredictionResultDriverDTO) -> TextualReportDriverDTO:
        llm_version = row.model_versions.get("llm_version")
        try:
            driver = self._textual_registry.resolveTextualReportDriver(llm_version, row.model_snapshot)
            if llm_version == "v1":
                request = GenerateTextualReportDriverDTO(
                    classification=prediction.classification, confidence=prediction.confidence, llm_version="v1",
                )
            else:
                snapshot = row.model_snapshot
                if snapshot.get("schema_version") == 2:
                    role = "benign_branch" if prediction.route == "benigno" else "malignant_branch"
                    component = next(item for item in snapshot["components"] if item["role"] == role)
                    request = GenerateTextualReportDriverDTO(
                        classification={"id": prediction.final_class, "label": prediction.classification_label,
                                        "binary": prediction.route, "confidence": prediction.confidence},
                        classes=[{"id": item["id"], "label": item["label"], "binary": prediction.route}
                                 for item in component["classes"]],
                        class_scores=dict(prediction.branch_scores), heatmap_features=prediction.heatmap_features,
                        route=prediction.route, binary_scores=dict(prediction.binary_scores),
                        binary_heatmap_features=prediction.binary_heatmap_features,
                        llm_version=llm_version, prompt_version=snapshot["textual_config"]["prompt_version"],
                    )
                else:
                    request = GenerateTextualReportDriverDTO(
                        classification={"id": prediction.classification, "label": prediction.classification_label,
                                        "binary": prediction.binary_classification, "confidence": prediction.confidence},
                        classes=[{key: item[key] for key in ("id", "label", "binary")}
                                 for item in snapshot["classes"]],
                        class_scores=dict(prediction.class_scores),
                        heatmap_features=prediction.heatmap_features,
                        llm_version=llm_version, prompt_version=snapshot["textual_config"]["prompt_version"],
                    )
        except (ValueError, KeyError, TypeError):
            raise DomainValidationError("model_snapshot_mismatch", "Textual configuration is incompatible") from None
        result = driver.generateReport(request)
        provenance = result.report_generation
        if provenance is None or provenance.llm_version != llm_version:
            raise DomainValidationError("textual_config_snapshot_mismatch", "Textual provenance is incompatible")
        if row.model_snapshot is not None:
            frozen = row.model_snapshot["textual_config"]
            for name in ("llm_version", "prompt_version", "prompt_hash", "provider_requested", "model_requested", "config_hash"):
                if getattr(provenance, name) != frozen.get(name):
                    raise DomainValidationError("textual_config_snapshot_mismatch", "Textual provenance is incompatible")
        if llm_version == "v1":
            if not result.report_text:
                raise DomainValidationError("textual_config_snapshot_mismatch", "Legacy text is unavailable")
            return result
        if result.content is None:
            raise DomainValidationError("textual_config_snapshot_mismatch", "Structured text is unavailable")
        content = result.content
        if llm_version == "v3":
            if content.clinical_summary is None:
                raise DomainValidationError("textual_config_snapshot_mismatch", "V3 clinical summary is unavailable")
            route = prediction.route or prediction.binary_classification
            note = (
                "Nota de revisão — remover antes de finalizar: confira a classificação e os mapas antes de assinar. "
                f"Rota automatizada: {route}. Score técnico de confiança {prediction.confidence:.6g} em escala 0–1; "
                "não corresponde a probabilidade clínica calibrada. Este pré-laudo é assistivo e não substitui "
                "a avaliação histopatológica."
            )
            return TextualReportDriverDTO(
                report_text=f"{content.clinical_summary}\n\n{note}",
                content=content,
                report_generation=provenance,
            )
        lines = [
            "Pré-laudo automatizado assistivo (não substitui avaliação profissional).",
            f"Classe principal: {prediction.classification_label} ({prediction.classification}).",
            f"Rota binária: {prediction.route or prediction.binary_classification}.",
            f"Score da classe: {prediction.confidence:.6g}.",
            "Scores: " + "; ".join(f"{entry.id}={request.class_scores[entry.id]:.6g}" for entry in request.classes) + ".",
            content.summary,
        ]
        if content.heatmap_description is not None:
            lines.append(content.heatmap_description)
        lines.extend(content.limitations)
        return TextualReportDriverDTO(
            report_text="\n".join(lines), content=content, report_generation=provenance,
        )
