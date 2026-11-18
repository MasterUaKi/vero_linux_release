# ==============================================================================
# File Name:   generate_pdf_report.py
# Version:     1.4.0
# Date:        2026-11-18
# Author:      Oleh Riabtsev / AI Assistant
# Description: DE: PDF-Meldebogen- / Stammblatt-Generator gemäß Corporate Design
#                  der Universität Vechta und d.3-DMS-Vorgaben. Kopf- und Fußzeilen
#                  sowie Dokumenttypen werden aus config.cfg geladen.
#              EN: PDF Meldebogen / Stammblatt Generator conforming strictly to
#                  University of Vechta Corporate Design Manual and d.3 DMS rules.
#                  Headers, footers, and document types are loaded from config.cfg.
# ==============================================================================

import html
import logging
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config_loader import (
    PDF_INSTITUTION_DE,
    PDF_INSTITUTION_EN,
    PDF_FOOTER_APPLICATION,
    PDF_FOOTER_FUNDING,
    D3_DOC_TYPE_APPLICATION,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)

# === DE: OFFIZIELLE FARBPALETTE UNIVERSITÄT VECHTA | EN: OFFICIAL UNI VECHTA COLOR PALETTE ===
COLOR_UNI_RED = colors.HexColor("#C10B25")         # CMYK 0/100/80/20
COLOR_UNI_BLACK = colors.HexColor("#000000")       # CMYK 0/0/0/100
COLOR_UNI_GRAY = colors.HexColor("#888888")        # CMYK 0/0/0/60
COLOR_UNI_LIGHT_GRAY = colors.HexColor("#EDEDED")  # CMYK 0/0/0/10


class NumberedCanvas(canvas.Canvas):
    """
    DE: Benutzerdefinierter Canvas für zweistufige Seitennummerierung ('Seite X von Y')
        sowie Kopf- und Fußzeilen gemäß Corporate Design der Universität Vechta.
    EN: Custom Canvas for two-pass page numbering ('Seite X von Y') and header/footer
        rendering following University of Vechta Corporate Design guidelines.
    """

    custom_footer_left = PDF_FOOTER_APPLICATION

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        """
        DE: Zeichnet Kopfzeile (Universität Vechta) und Fußzeile mit Seitenzahl.
        EN: Draws header (Universität Vechta) and footer with page numbering.
        """
        self.saveState()

        page_width, page_height = A4
        margin = 1.5 * cm

        # --- DE: KOPFZEILE | EN: HEADER ---
        self.setFont("Helvetica-Bold", 10)
        self.setFillColor(COLOR_UNI_RED)
        self.drawString(margin, page_height - 1.2 * cm, PDF_INSTITUTION_DE)

        self.setFont("Helvetica-Oblique", 8)
        self.setFillColor(COLOR_UNI_GRAY)
        self.drawString(margin + 3.3 * cm, page_height - 1.2 * cm, PDF_INSTITUTION_EN)

        # --- DE: FUSSZEILE | EN: FOOTER ---
        self.setFont("Helvetica", 8)
        self.setFillColor(COLOR_UNI_GRAY)

        self.setStrokeColor(COLOR_UNI_RED)
        self.setLineWidth(1.0)
        self.line(margin, 1.3 * cm, page_width - margin, 1.3 * cm)

        footer_left = getattr(
            self,
            "custom_footer_left",
            PDF_FOOTER_APPLICATION
        )
        footer_right = f"Seite {self._pageNumber} von {page_count}"

        self.drawString(margin, 0.8 * cm, footer_left)
        self.drawRightString(page_width - margin, 0.8 * cm, footer_right)

        self.restoreState()


class VeROPDFGenerator:
    """
    DE: Generator für offizielle PDF-Meldebögen nach Standard der Universität Vechta.
    EN: Generator for official PDF Meldebogen reports following University of Vechta standards.
    """

    @staticmethod
    def _format_cell_text(text: str) -> str:
        """
        DE: Maskiert HTML-Sonderzeichen und wandelt Zeilenumbrüche in <br/> um.
        EN: Escapes special HTML characters and converts newlines into <br/>.
        """
        if not text:
            return "-"
        escaped = html.escape(str(text))
        return escaped.replace("\n", "<br/>")

    @classmethod
    def generate_pdf(
        cls,
        pdf_groups_data: list,
        output_filepath: str,
        vero_id: str = "UNBEKANNT",
        title: str = "",
        is_funding: bool = None
    ) -> bool:
        """
        DE: Erzeugt das PDF-Dokument (Antragsanmeldung oder Projektanzeige/Meldebogen)
            mit den in config.cfg hinterlegten Fußzeilen.
        EN: Generates the PDF document (Antragsanmeldung or Projektanzeige/Meldebogen)
            using footer texts configured in config.cfg.
        """
        try:
            if is_funding is None:
                first_group_name = pdf_groups_data[0].get("group_name", "") if pdf_groups_data else ""
                is_funding = ("förderanzeige" in first_group_name.lower()) or ("funding" in first_group_name.lower())

            if is_funding:
                doc_heading = f"Projektanzeige / {D3_DOC_TYPE_APPLICATION}"
                footer_text = PDF_FOOTER_FUNDING
            else:
                doc_heading = "Antragsanmeldung"
                footer_text = PDF_FOOTER_APPLICATION

            class DynamicNumberedCanvas(NumberedCanvas):
                custom_footer_left = footer_text

            doc = SimpleDocTemplate(
                output_filepath,
                pagesize=A4,
                leftMargin=1.5 * cm,
                rightMargin=1.5 * cm,
                topMargin=1.8 * cm,
                bottomMargin=1.8 * cm
            )

            styles = getSampleStyleSheet()

            doc_title_style = ParagraphStyle(
                'DocTitle',
                parent=styles['Heading1'],
                fontName='Helvetica-Bold',
                fontSize=15,
                leading=18,
                textColor=COLOR_UNI_RED,
                spaceAfter=2
            )

            betreff_style = ParagraphStyle(
                'DocBetreff',
                parent=styles['Normal'],
                fontName='Helvetica-Bold',
                fontSize=10,
                leading=13,
                textColor=COLOR_UNI_BLACK,
                spaceAfter=4
            )

            meta_style = ParagraphStyle(
                'DocMeta',
                parent=styles['Normal'],
                fontName='Helvetica',
                fontSize=8.5,
                leading=11,
                textColor=COLOR_UNI_GRAY,
                spaceAfter=8
            )

            group_header_style = ParagraphStyle(
                'GroupHeader',
                parent=styles['Heading2'],
                fontName='Helvetica-Bold',
                fontSize=10.5,
                leading=13,
                textColor=COLOR_UNI_RED,
                spaceBefore=8,
                spaceAfter=4
            )

            cell_label_style = ParagraphStyle(
                'CellLabel',
                parent=styles['Normal'],
                fontName='Helvetica-Bold',
                fontSize=8.0,
                leading=10.5,
                textColor=COLOR_UNI_BLACK
            )

            cell_val_style = ParagraphStyle(
                'CellValue',
                parent=styles['Normal'],
                fontName='Helvetica',
                fontSize=8.0,
                leading=10.5,
                textColor=COLOR_UNI_BLACK
            )

            story = []

            # --- DE: 1. DOKUMENTENKOPF | EN: 1. DOCUMENT HEADER ---
            story.append(Paragraph(doc_heading, doc_title_style))

            suffix = D3_DOC_TYPE_APPLICATION if is_funding else "Antragsanmeldung"
            betreff_text = f"Betreff: {title}/{suffix}" if title else f"Betreff: {suffix} ({vero_id})"
            story.append(Paragraph(html.escape(betreff_text), betreff_style))

            creation_date = datetime.now().strftime("%d.%m.%Y %H:%M")
            meta_text = (
                f"<b>Vero_ID:</b> {vero_id} &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>Dokumenttyp:</b> {suffix} &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>Datum:</b> {creation_date}"
            )
            story.append(Paragraph(meta_text, meta_style))

            story.append(HRFlowable(
                width="100%",
                thickness=1.2,
                color=COLOR_UNI_RED,
                spaceBefore=0,
                spaceAfter=6
            ))

            # --- DE: 2. TABELLENGRUPPEN | EN: 2. TABLE GROUPS ---
            col_widths = [6.2 * cm, 11.8 * cm]

            for group in pdf_groups_data:
                group_name = group.get("group_name", "")
                fields = group.get("fields", [])

                if not fields:
                    continue

                story.append(Paragraph(group_name, group_header_style))

                table_data = []
                for field in fields:
                    lbl = field.get("label", "")
                    val = cls._format_cell_text(field.get("value", ""))

                    p_lbl = Paragraph(lbl, cell_label_style)
                    p_val = Paragraph(val, cell_val_style)

                    table_data.append([p_lbl, p_val])

                t_style = TableStyle([
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('BACKGROUND', (0, 0), (0, -1), COLOR_UNI_LIGHT_GRAY),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D0D0")),
                    ('TOPPADDING', (0, 0), (-1, -1), 3.5),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5),
                    ('LEFTPADDING', (0, 0), (-1, -1), 5),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 5),
                ])

                for row_idx in range(len(table_data)):
                    if row_idx % 2 == 1:
                        t_style.add('BACKGROUND', (1, row_idx), (1, row_idx), colors.HexColor("#FAFAFA"))

                table = Table(table_data, colWidths=col_widths, style=t_style)
                story.append(table)
                story.append(Spacer(1, 4))

            doc.build(story, canvasmaker=DynamicNumberedCanvas)
            logging.info(
                f"DE: PDF {suffix} erfolgreich generiert: {output_filepath} | "
                f"EN: PDF {suffix} generated successfully: {output_filepath}"
            )
            return True

        except Exception as e:
            logging.error(
                f"DE: Fehler bei der PDF-Generierung: {str(e)} | "
                f"EN: Error during PDF generation: {str(e)}",
                exc_info=True
            )
            return False


# === DE: LOKALER SELBSTTEST | EN: LOCAL SELF-TEST ===
if __name__ == "__main__":
    from dspace_to_d3_mapper import DSpaceToD3Mapper

    sample_dspace_data = {
        "workflow_item_id": 53,
        "item_info": {
            "uuid": "a9044950-83aa-46ce-88ad-da8468e83d5e"
        },
        "metadata": {
            "dc.title": ["D3 Programe Integration"],
            "veroAP.acronym": ["D3PI"],
            "veroAP.fundingAmount": ["100000 €"],
            "veroAP.funding.funderlist": ["Bundesministerium der Finanzen (BMF)"],
            "veroAP.email.contact": ["oleh.riabtsev@uni-vechta.de"],
            "dc.description.provenance": [
                "Submitted by Oleh Riabtsev on 2026-07-22T10:18:52Z",
                "Approved customReviewStep on 2026-07-22T10:20:17Z",
                "Approved customEditStep on 2026-07-22T10:22:28Z",
                "Approved customFinalEditStep on 2026-07-22T10:23:23Z"
            ]
        }
    }

    pdf_data = DSpaceToD3Mapper.get_pdf_report_data(sample_dspace_data)
    v_id = sample_dspace_data["item_info"]["uuid"]
    proj_title = sample_dspace_data["metadata"]["dc.title"][0]

    filename = f"Meldebogen_{v_id[:8]}.pdf"
    VeROPDFGenerator.generate_pdf(
        pdf_groups_data=pdf_data,
        output_filepath=filename,
        vero_id=v_id,
        title=proj_title
    )