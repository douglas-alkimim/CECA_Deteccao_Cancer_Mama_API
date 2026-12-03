import base64
import re
from io import BytesIO

import pytest
from PIL import Image
from reportlab import rl_config

from src.drivers.ImpleReportLabPreReportPdfDriver import (
    ImpleReportLabPreReportPdfDriver,
)
from src.dto.GeneratePreReportPdfDriverDTO import GeneratePreReportPdfDriverDTO


def _imageBase64(color: str) -> str:
    image = Image.new("RGB", (400, 220), color)
    output = BytesIO()
    image.save(output, format="PNG")
    return base64.b64encode(output.getvalue()).decode("ascii")


def _pdfText(pdf: bytes) -> bytes:
    # Uncompressed PDF text operators may split a literal across several Tj runs.
    return b"".join(re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", pdf))


def test_generates_pdf_with_three_embedded_images_in_the_composite_case():
    driver = ImpleReportLabPreReportPdfDriver()
    pdf = driver.generatePdf(
        GeneratePreReportPdfDriverDTO(
            laudo_id="550e8400-e29b-41d4-a716-446655440000",
            classification="Maligno",
            input_image_base64=_imageBase64("blue"),
            heatmap_base64=_imageBase64("red"),
            binary_heatmap_base64=_imageBase64("green"),
        )
    )

    assert pdf.startswith(b"%PDF-")
    assert pdf.count(b"/Subtype /Image") == 3


def test_rejects_invalid_image():
    driver = ImpleReportLabPreReportPdfDriver()
    with pytest.raises(ValueError, match="Invalid report image"):
        driver.generatePdf(
            GeneratePreReportPdfDriverDTO(
                laudo_id="550e8400-e29b-41d4-a716-446655440000",
                classification="Maligno",
                input_image_base64="not-base64",
                heatmap_base64=_imageBase64("red"),
            )
        )


def test_pdf_contains_the_two_persisted_paragraphs_without_technical_lists(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    dto = GeneratePreReportPdfDriverDTO(
        laudo_id="synthetic-report", classification="class_a", classification_label="Stored label",
        binary_classification="benigno", confidence=.68,
        class_scores={"class_a": .68, "class_b": .22, "class_c": .1},
        binary_scores={"benigno": .68, "maligno": .32},
        report=("A classificação automatizada favorece Stored label (class_a), no grupo benigno, "
                "como hipótese assistiva sujeita à validação histopatológica.\n\n"
                "Nota de revisão — remover antes de finalizar: score técnico 0.68; "
                "não corresponde a probabilidade clínica calibrada."),
        report_generation=dict(llm_version="v2", prompt_version="v2", provider_requested="codex",
            provider_effective="template", fallback=True, fallback_reason="tool_event",
            model_requested="gpt-5.6-luna", model_effective=None, prompt_hash="a" * 64,
            config_hash="b" * 64, prompt="PRIVATE_PROMPT", endpoint="http://PRIVATE_ENDPOINT"),
        input_image_base64=_imageBase64("blue"), heatmap_base64=_imageBase64("red"),
        binary_heatmap_base64=_imageBase64("green"))
    pdf = ImpleReportLabPreReportPdfDriver().generatePdf(dto)
    assert pdf.startswith(b"%PDF-")
    text = _pdfText(pdf)
    for fragment in (b"class_a", b"Stored label", b"benigno", b"0.68", b"Nota de revis"):
        assert fragment in text
    assert b"Helvetica-BoldOblique" in pdf
    for fragment in (b"class_b: 0.22", b"class_c: 0.1", b"maligno: 0.32",
                     b"gpt-5.6-luna", b"tool_event", b"a" * 64, b"b" * 64, b"PRIVATE",
                     b"Checkpoints"):
        assert fragment not in pdf
    assert pdf.count(b"/Subtype /Image") == 3


def test_legacy_pdf_has_no_invented_provenance_or_text(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    pdf = ImpleReportLabPreReportPdfDriver().generatePdf(GeneratePreReportPdfDriverDTO(
        "synthetic-legacy", "cancer", _imageBase64("blue"), _imageBase64("red")))
    assert b"cancer" in pdf
    assert b"Provider" not in pdf and b"Fallback" not in pdf
    assert b"None" not in _pdfText(pdf)


def test_long_persisted_text_splits_over_pages_without_loss(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    report = "\n\n".join(f"Stored paragraph {i}: " + "synthetic assistive text " * 15 for i in range(40))
    pdf = ImpleReportLabPreReportPdfDriver().generatePdf(GeneratePreReportPdfDriverDTO(
        "synthetic-long", "class_a", _imageBase64("blue"), _imageBase64("red"),
        classification_label="Label " * 200, report=report))
    assert b"Stored paragraph 0:" in pdf and b"Stored paragraph 39:" in pdf
    assert pdf.count(b"/Type /Page\n") > 1
    assert pdf.count(b"/Subtype /Image") == 2


@pytest.mark.parametrize("invalid_image", [None, "", "@@@", base64.b64encode(b"not an image").decode("ascii"), base64.b64encode(b"\x89PNG\r\n\x1a\ntruncated").decode("ascii")])
def test_rejects_invalid_persisted_images_in_either_position(invalid_image):
    for original, heatmap in ((invalid_image, _imageBase64("red")), (_imageBase64("blue"), invalid_image)):
        with pytest.raises(ValueError, match="Invalid report image"):
            ImpleReportLabPreReportPdfDriver().generatePdf(GeneratePreReportPdfDriverDTO(
                "synthetic-invalid", "cancer", original, heatmap))


def test_rejects_image_exceeding_decoder_safety_limit(monkeypatch):
    original, heatmap = _imageBase64("blue"), _imageBase64("red")
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    with pytest.raises(ValueError, match="Invalid report image"):
        ImpleReportLabPreReportPdfDriver().generatePdf(GeneratePreReportPdfDriverDTO(
            "synthetic-limit", "cancer", original, heatmap))
