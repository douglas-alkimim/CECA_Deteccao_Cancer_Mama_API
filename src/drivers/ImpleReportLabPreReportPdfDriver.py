import base64
import binascii
from io import BytesIO
from xml.sax.saxutils import escape

from PIL import Image as PillowImage
from PIL import ImageOps, UnidentifiedImageError
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.drivers.InterPreReportPdfDriver import InterPreReportPdfDriver
from src.dto.GeneratePreReportPdfDriverDTO import GeneratePreReportPdfDriverDTO


class ImpleReportLabPreReportPdfDriver(InterPreReportPdfDriver):
    def _prepareImage(self, encoded: str) -> tuple[BytesIO, int, int]:
        try:
            raw = base64.b64decode(encoded, validate=True)
            with PillowImage.open(BytesIO(raw)) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((1400, 1000))
                width, height = image.size
                output = BytesIO()
                image.save(output, format="JPEG", quality=88)
                output.seek(0)
                return output, width, height
        except (
            binascii.Error, OSError, UnidentifiedImageError, ValueError, TypeError,
            PillowImage.DecompressionBombError,
        ) as exc:
            raise ValueError("Invalid report image") from exc

    def generatePdf(self, dto: GeneratePreReportPdfDriverDTO) -> bytes:
        original, original_width, original_height = self._prepareImage(
            dto.input_image_base64
        )
        heatmap, heatmap_width, heatmap_height = self._prepareImage(
            dto.heatmap_base64
        )
        binary_heatmap = None
        if dto.binary_heatmap_base64 is not None:
            binary_heatmap = self._prepareImage(dto.binary_heatmap_base64)

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "PreReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=17,
            leading=22,
            textColor=colors.HexColor("#17324D"),
            spaceAfter=10,
        )
        body_style = ParagraphStyle(
            "PreReportBody", parent=styles["BodyText"], fontSize=10, leading=14
        )
        review_style = ParagraphStyle(
            "PreReportReview",
            parent=body_style,
            fontName="Helvetica-BoldOblique",
        )
        caption_style = ParagraphStyle(
            "PreReportCaption",
            parent=styles["Heading2"],
            fontSize=11,
            leading=14,
            alignment=TA_CENTER,
            spaceBefore=0,
            spaceAfter=5,
        )
        note_style = ParagraphStyle(
            "PreReportNote",
            parent=body_style,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#555555"),
        )

        output = BytesIO()
        document = SimpleDocTemplate(
            output,
            pagesize=A4,
            leftMargin=22 * mm,
            rightMargin=22 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title=f"Pré-laudo {dto.laudo_id}",
        )
        story = [
            Paragraph("PRÉ-LAUDO HISTOPATOLÓGICO", title_style),
            Paragraph(f"ID do laudo: {escape(dto.laudo_id)}", body_style),
            Spacer(1, 10),
        ]

        if dto.report is not None:
            story.append(Paragraph("PRÉ-LAUDO ASSISTIVO", ParagraphStyle(
                "PreReportSection", parent=styles["Heading2"], fontSize=11,
                leading=14, textColor=colors.HexColor("#17324D"), spaceAfter=7,
            )))
            # ReportLab markup must never interpret persisted/provider text.
            for index, paragraph in enumerate(dto.report.split("\n\n")):
                paragraph_style = review_style if index == 1 else body_style
                story.append(Paragraph(
                    escape(paragraph).replace("\n", "<br/>"), paragraph_style
                ))
                story.append(Spacer(1, 7))
        else:
            display = dto.classification_label or dto.classification
            if dto.classification_label and dto.classification_label != dto.classification:
                display = f"{dto.classification_label} ({dto.classification})"
            story.append(Paragraph(
                f"<b>Classificação automatizada:</b> {escape(display)}", body_style
            ))

        image_sections = [("Imagem original", original, original_width, original_height)]
        if binary_heatmap is not None:
            stream, width, height = binary_heatmap
            image_sections.append(("Mapa de relevância da decisão binária", stream, width, height))
        image_sections.append(("Mapa de relevância da classe do ramo", heatmap, heatmap_width, heatmap_height))
        by_label = {label: (stream, width, height) for label, stream, width, height in image_sections}
        ordered = (
            "Imagem original",
            "Mapa de relevância da decisão binária",
            "Mapa de relevância da classe do ramo",
        )
        image_cells = []
        for label in ordered:
            prepared = by_label.get(label)
            if prepared is None:
                image_cells.append(Paragraph("Indisponível", note_style))
                continue
            stream, width, height = prepared
            scale = min(1, (48 * mm) / width, (45 * mm) / height)
            image_cells.append(Image(stream, width=width * scale, height=height * scale))
        image_table = Table(
            [image_cells, [Paragraph(label, caption_style) for label in ordered]],
            colWidths=[53 * mm] * 3,
            rowHeights=[48 * mm, 12 * mm],
            hAlign="CENTER",
        )
        image_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F2F5F3")),
            ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#DCE5DF")),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DCE5DF")),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.extend([
            Spacer(1, 10),
            Paragraph("IMAGENS DE APOIO", ParagraphStyle(
                "PreReportImages", parent=styles["Heading2"], fontSize=11,
                leading=14, textColor=colors.HexColor("#17324D"), spaceAfter=7,
            )),
            KeepTogether([image_table]),
        ])

        if binary_heatmap is not None:
            story.append(Paragraph(
                "Os mapas representam relevância relativa do modelo e não identificam "
                "tumor ou localização anatômica.",
                note_style,
            ))

        story.extend(
            [
                Spacer(1, 17),
                Paragraph(
                    "Este pré-laudo é gerado automaticamente e não substitui "
                    "a avaliação de um profissional de saúde.",
                    note_style,
                ),
            ]
        )
        document.build(story)
        return output.getvalue()
