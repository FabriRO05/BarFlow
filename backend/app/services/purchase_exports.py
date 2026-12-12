import csv
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle


def safe_cell(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
    ):
        return "'" + value
    return value


def csv_export(detail):
    stream = StringIO(newline="")
    writer = csv.writer(stream)

    def row(*values):
        writer.writerow(safe_cell(value) for value in values)

    row("Lista", detail["id"], detail["titulo"], "Estado", detail["estado"])
    if detail["evento_id"] is not None:
        row("Evento", detail["evento_id"], "Versión del cálculo", detail["version"])
    row("Creada (UTC)", detail["creado_en"], "Moneda", detail["moneda"])
    row("Total estimado conocido", detail["total_estimado_conocido"],
        "Líneas planificadas sin precio", detail["lineas_sin_precio"])
    row()
    row("Presentación", "Bebida", "Marca", "Envase", "ml", "Sugerida", "Planificada", "Comprada (UTC)",
        "Recibida", "Pendiente", "Costo unitario estimado", "Subtotal estimado", "Costo unitario real")
    for item in detail["items"]:
        row(item["presentacion_id"], item["bebida_nombre"], item["bebida_marca"], item["envase"],
            item["volumen_envase_ml"], item["cantidad_sugerida"], item["cantidad_planificada"], item["comprado_en"],
            item["cantidad_recibida"], item["cantidad_pendiente"], item["costo_unitario_estimado"],
            item["subtotal_estimado"], item["costo_unitario_compra"])
    return stream.getvalue()


def pdf_amount(value):
    if value is None:
        return "Sin precio"
    localized = format(Decimal(value), ",.2f").translate(str.maketrans(",.", ".,"))
    return f"ARS {localized}"


def pdf_export(detail, local_id, *, generated_at=None):
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=59, bottomMargin=42,
        title=f"Lista de compra {detail['id']} · BarFlow", author="BarFlow", pageCompression=1,
    )
    ink = colors.HexColor("#142632")
    muted = colors.HexColor("#445C68")
    border = colors.HexColor("#D6E0E4")
    accent = colors.HexColor("#0E4651")
    body = ParagraphStyle("PurchaseBody", fontName="Helvetica", fontSize=9, leading=13, textColor=ink)
    numeric = ParagraphStyle("PurchaseNumber", parent=body, alignment=TA_RIGHT)
    title = ParagraphStyle("PurchaseTitle", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22)
    heading = ParagraphStyle("PurchaseHeading", parent=body, fontName="Helvetica-Bold", fontSize=8, leading=11,
                             textColor=colors.white)
    total = ParagraphStyle("PurchaseTotal", parent=body, fontName="Helvetica-Bold", fontSize=11, leading=15)

    def paragraph(value, style=body):
        return Paragraph(escape(str(value)), style)

    def page_frame(pdf, doc):
        width, height = doc.pagesize
        left, right = doc.leftMargin, width - doc.rightMargin
        pdf.saveState()
        pdf.setFillColor(accent)
        pdf.setFont("Helvetica-Bold", 13)
        pdf.drawString(left, height - 33, "BarFlow")
        pdf.setStrokeColor(border)
        pdf.line(left, height - 43, right, height - 43)
        pdf.line(left, 34, right, 34)
        pdf.setFillColor(muted)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(left, 22, f"Local {local_id} · Lista {detail['id']}")
        pdf.drawRightString(right, 22, f"Página {doc.page}")
        pdf.restoreState()

    generated = (generated_at or datetime.now(UTC)).astimezone(UTC)
    states = {"borrador": "Borrador", "activa": "Activa", "cerrada": "Cerrada", "cancelada": "Cancelada"}
    story = [
        paragraph("Lista de compra", title),
        paragraph(detail["titulo"], total),
        Spacer(1, 7),
        paragraph(f"Local {local_id} · Lista {detail['id']} · Estado: {states[detail['estado']]}"),
        paragraph(f"Generado el {generated:%d/%m/%Y a las %H:%M} UTC"),
    ]
    if detail["evento_id"] is not None:
        story.append(paragraph(f"Evento {detail['evento_id']} · Versión de cálculo {detail['version']}"))
    story.extend([
        Spacer(1, 10),
        paragraph(f"Total estimado conocido: {pdf_amount(detail['total_estimado_conocido'])}", total),
    ])
    missing = sum(item["costo_unitario_estimado"] is None for item in detail["items"])
    if missing:
        story.append(paragraph(f"Precios desconocidos: {missing} ítem(s). El total incluye solo importes conocidos."))
    story.append(Spacer(1, 12))

    columns = ("Bebida y presentación", "Planificada", "Comprada", "Recibida", "Pendiente", "Costo unitario estimado",
               "Subtotal estimado")
    rows = [[paragraph(label, heading) for label in columns]]
    for item in detail["items"]:
        beverage = " ".join(part for part in (item["bebida_nombre"], item["bebida_marca"]) if part)
        label = f"{beverage} · {item['envase']} · {item['volumen_envase_ml']} ml"
        planned = item["cantidad_planificada"]
        values = (
            planned, planned if item["comprado_en"] is not None else "0",
            item["cantidad_recibida"], item["cantidad_pendiente"],
            pdf_amount(item["costo_unitario_estimado"]), pdf_amount(item["subtotal_estimado"]),
        )
        rows.append([paragraph(label), *(paragraph(value, numeric) for value in values)])

    if detail["items"]:
        # El marco predeterminado deja 6 puntos de relleno a cada lado.
        available_width = document.width - 12
        widths = [available_width * weight / 100 for weight in (27, 11, 10, 9, 10, 16, 17)]
        table = LongTable(rows, colWidths=widths, hAlign="LEFT", repeatRows=1, splitInRow=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), accent),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F7")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, -1), (-1, -1), 0.5, border),
        ]))
        story.append(table)
    else:
        story.append(paragraph("La lista no tiene ítems."))
    document.build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    return output.getvalue()
