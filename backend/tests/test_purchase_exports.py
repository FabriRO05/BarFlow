import base64
import re
import zlib
from datetime import UTC, datetime

from backend.app.services.purchase_exports import pdf_export


def page_streams(pdf):
    assert pdf.startswith(b"%PDF-")
    trailer = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", pdf)
    assert trailer and pdf[int(trailer[1]):].startswith(b"xref")
    # ReportLab usa ASCII85 y Flate para los flujos de contenido de estas páginas sin imágenes.
    streams = re.findall(rb"\nstream\r?\n(.*?)endstream", pdf, re.S)
    assert len(streams) == len(re.findall(rb"/Type /Page\b", pdf)) > 0
    return [zlib.decompress(base64.a85decode(stream.strip(), adobe=True)) for stream in streams]


def projected_item(**changes):
    return {
        "bebida_nombre": "Café de la Peña", "bebida_marca": "Año Único", "envase": "Botellón",
        "volumen_envase_ml": 750, "cantidad_planificada": "2", "comprado_en": "2026-12-12T12:00:00Z",
        "cantidad_recibida": "1", "cantidad_pendiente": "1", "costo_unitario_estimado": "1234.50",
        "subtotal_estimado": "2469.00",
    } | changes


def projected_list(items):
    return {
        "id": "31", "titulo": "Reposición <b>rápida</b> & café", "estado": "activa",
        "evento_id": "4", "version": 2, "total_estimado_conocido": "2469.00", "items": items,
    }


def test_pdf_contains_identification_spanish_text_and_distinct_costs():
    detail = projected_list([
        projected_item(),
        projected_item(bebida_nombre="Sin cotización", costo_unitario_estimado=None, subtotal_estimado=None),
        projected_item(bebida_nombre="Bonificada", costo_unitario_estimado="0.00", subtotal_estimado="0.00"),
    ])
    pdf = pdf_export(detail, 7, generated_at=datetime(2026, 12, 12, 16, 10, tzinfo=UTC))
    page, = page_streams(pdf)
    assert b"/MediaBox [ 0 0 595.2756 841.8898 ]" in pdf
    assert b"BarFlow" in page
    assert rb"Local 7 \267 Lista 31" in page and rb"P\341gina 1" in page
    assert rb"Reposici\363n" in page and rb"r\341pida" in page and rb"Caf\351 de la Pe\361a" in page
    assert rb"Botell\363n" in page and b"750 ml" in page
    assert b"Generado el 12/12/2026 a las 16:10 UTC" in page
    assert rb"Evento 4 \267 Versi\363n de c\341lculo 2" in page
    assert b"Estado: Activa" in page and b"Total estimado conocido: ARS 2.469,00" in page
    assert b"ARS 1.234,50" in page and page.count(b"ARS 2.469,00") == 2
    assert page.count(b"Sin precio") == 2 and page.count(b"ARS 0,00") == 2
    assert rb"Precios desconocidos: 1 \355tem" in page


def test_pdf_paginates_long_lists_and_repeats_headers():
    items = [
        projected_item(bebida_nombre="X" * 100, bebida_marca="Y" * 100,
                       envase=f"Presentación larga Fila {index:03d}")
        for index in range(50)
    ]
    pages = page_streams(pdf_export(projected_list(items), 7))
    assert len(pages) >= 3
    for index, page in enumerate(pages, start=1):
        assert rb"Bebida y presentaci\363n" in page
        assert fr"P\341gina {index}".encode("ascii") in page
    contents = b" ".join(pages)
    for index in range(50):
        assert f"Fila {index:03d}".encode("ascii") in contents
    assert b"X" * 100 not in contents and b"Y" * 100 not in contents


def test_pdf_allows_empty_restock_list():
    detail = projected_list([]) | {"evento_id": None, "version": None, "total_estimado_conocido": "0.00"}
    page, = page_streams(pdf_export(detail, 7))
    assert rb"La lista no tiene \355tems." in page
    assert b"Total estimado conocido: ARS 0,00" in page
    assert b"Evento" not in page and b"Precios desconocidos" not in page
