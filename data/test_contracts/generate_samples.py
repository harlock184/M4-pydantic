"""Generador de contratos de prueba (DEV-ONLY) para LegalMove.

Produce 2 pares de "contratos escaneados" (4 imágenes PNG) que sirven como
fixtures para probar el pipeline de visión + agentes.

⚠️  Pillow NO es una dependencia de ejecución de LegalMove. Sólo se usa aquí,
    para (re)generar las imágenes de prueba. No está en requirements.txt.

Uso:
    pip install Pillow        # sólo si necesitas regenerar los fixtures
    python data/test_contracts/generate_samples.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent

# --- Fuentes (macOS). Con respaldo a la fuente por defecto de PIL. ---
_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/System/Library/Fonts/Times.ttc",
]


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


PAGE_W, PAGE_H = 950, 1250
MARGIN = 80
BG = (250, 249, 245)   # blanco hueso (aspecto de papel escaneado)
INK = (25, 25, 28)


def _wrap(draw, text, font, max_w):
    """Ajuste de línea por ancho de píxel."""
    words = text.split()
    lines, cur = [], ""
    for w in words:
        probe = f"{cur} {w}".strip()
        if draw.textlength(probe, font=font) <= max_w:
            cur = probe
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def render_contract(filename: str, title: str, blocks: list[tuple[str, str]]) -> Path:
    """Renderiza un documento a PNG.

    blocks: lista de (encabezado, cuerpo). Encabezado puede ser '' para texto suelto.
    """
    img = Image.new("RGB", (PAGE_W, PAGE_H), BG)
    draw = ImageDraw.Draw(img)

    title_font = _load_font(30)
    head_font = _load_font(21)
    body_font = _load_font(19)

    max_w = PAGE_W - 2 * MARGIN
    y = MARGIN

    # Título centrado
    tw = draw.textlength(title, font=title_font)
    draw.text(((PAGE_W - tw) / 2, y), title, fill=INK, font=title_font)
    y += 46
    draw.line([(MARGIN, y), (PAGE_W - MARGIN, y)], fill=(120, 120, 120), width=1)
    y += 24

    for head, body in blocks:
        if head:
            for line in _wrap(draw, head, head_font, max_w):
                draw.text((MARGIN, y), line, fill=INK, font=head_font)
                y += 27
        if body:
            for line in _wrap(draw, body, body_font, max_w):
                draw.text((MARGIN, y), line, fill=INK, font=body_font)
                y += 25
        y += 12

    out = HERE / filename
    img.save(out, "PNG")
    return out


# --------------------------------------------------------------------------- #
#  PAR 1 — Contrato de Prestación de Servicios                                 #
# --------------------------------------------------------------------------- #
SERVICIOS_ORIGINAL = [
    ("CLÁUSULA 1. OBJETO.",
     "El PRESTADOR se obliga a prestar servicios de consultoría tecnológica al CLIENTE "
     "conforme al anexo técnico adjunto."),
    ("CLÁUSULA 2. DURACIÓN.",
     "El presente contrato tendrá una duración de DOCE (12) meses desde su firma."),
    ("CLÁUSULA 4. PAGO.",
     "El CLIENTE abonará honorarios de CINCO MIL EUROS (€5.000) mensuales, pagaderos "
     "dentro de los SESENTA (60) días siguientes a la emisión de cada factura."),
    ("CLÁUSULA 7. CONFIDENCIALIDAD.",
     "Las partes mantendrán la confidencialidad de la información durante DOS (2) años "
     "tras la terminación del contrato."),
    ("CLÁUSULA 9. JURISDICCIÓN.",
     "Para cualquier controversia, las partes se someten a los Juzgados y Tribunales "
     "de la ciudad de Madrid."),
]

SERVICIOS_ENMIENDA = [
    ("PRIMERA ENMIENDA — DISPOSICIÓN PRELIMINAR.",
     "La presente enmienda modifica el Contrato de Prestación de Servicios en las "
     "cláusulas que a continuación se detallan; el resto permanece inalterado."),
    ("CLÁUSULA 2. DURACIÓN.",
     "El contrato tendrá una duración de VEINTICUATRO (24) meses desde su firma."),
    ("CLÁUSULA 4. PAGO.",
     "El CLIENTE abonará honorarios de CINCO MIL QUINIENTOS EUROS (€5.500) mensuales, "
     "pagaderos dentro de los TREINTA (30) días siguientes a cada factura."),
    ("CLÁUSULA 7. CONFIDENCIALIDAD.",
     "Las partes mantendrán la confidencialidad durante CINCO (5) años tras la "
     "terminación del contrato."),
    ("CLÁUSULA 9. RESOLUCIÓN DE CONTROVERSIAS.",
     "Toda controversia se resolverá mediante ARBITRAJE administrado por la Corte de "
     "Arbitraje de Madrid, renunciando las partes al fuero judicial ordinario."),
    ("CLÁUSULA 11. PENALIZACIÓN POR MORA (NUEVA).",
     "El retraso en el pago devengará un interés moratorio del UNO COMA CINCO POR "
     "CIENTO (1,5%) mensual sobre las cantidades adeudadas."),
]

# --------------------------------------------------------------------------- #
#  PAR 2 — Contrato de Arrendamiento de Vivienda                               #
# --------------------------------------------------------------------------- #
ARRENDAMIENTO_ORIGINAL = [
    ("CLÁUSULA 1. OBJETO.",
     "El ARRENDADOR cede en arrendamiento al ARRENDATARIO la vivienda sita en "
     "Calle Mayor 123, 3.º B, Madrid."),
    ("CLÁUSULA 3. RENTA.",
     "La renta mensual se fija en MIL EUROS (€1.000), pagadera dentro de los primeros "
     "cinco días de cada mes."),
    ("CLÁUSULA 4. PLAZO.",
     "El arrendamiento tendrá un plazo de DOCE (12) meses, prorrogable por acuerdo."),
    ("CLÁUSULA 5. FIANZA.",
     "El ARRENDATARIO entrega una fianza equivalente a UNA (1) mensualidad de renta."),
    ("CLÁUSULA 8. MASCOTAS.",
     "No se permite la tenencia de mascotas en la vivienda arrendada."),
]

ARRENDAMIENTO_ENMIENDA = [
    ("PRIMERA ENMIENDA — DISPOSICIÓN PRELIMINAR.",
     "La presente enmienda modifica el Contrato de Arrendamiento en las cláusulas que "
     "se indican; las demás permanecen vigentes."),
    ("CLÁUSULA 3. RENTA.",
     "La renta mensual se fija en MIL CIEN EUROS (€1.100), lo que supone un incremento "
     "del DIEZ POR CIENTO (10%) respecto de la renta anterior."),
    ("CLÁUSULA 4. PLAZO.",
     "El arrendamiento tendrá un plazo de VEINTICUATRO (24) meses."),
    ("CLÁUSULA 5. FIANZA.",
     "El ARRENDATARIO entrega una fianza equivalente a DOS (2) mensualidades de renta."),
    ("CLÁUSULA 8. MASCOTAS.",
     "Se permite la tenencia de mascotas de hasta QUINCE (15) kilogramos, previa "
     "comunicación al ARRENDADOR."),
    ("CLÁUSULA 10. ACTUALIZACIÓN POR IPC (NUEVA).",
     "La renta se actualizará anualmente conforme a la variación del Índice de Precios "
     "al Consumo (IPC) publicado por el INE."),
]


def main() -> None:
    generated = [
        render_contract("contrato_servicios_original.png",
                        "CONTRATO DE PRESTACIÓN DE SERVICIOS", SERVICIOS_ORIGINAL),
        render_contract("contrato_servicios_enmienda.png",
                        "PRIMERA ENMIENDA AL CONTRATO DE SERVICIOS", SERVICIOS_ENMIENDA),
        render_contract("contrato_arrendamiento_original.png",
                        "CONTRATO DE ARRENDAMIENTO DE VIVIENDA", ARRENDAMIENTO_ORIGINAL),
        render_contract("contrato_arrendamiento_enmienda.png",
                        "PRIMERA ENMIENDA AL CONTRATO DE ARRENDAMIENTO", ARRENDAMIENTO_ENMIENDA),
    ]
    for p in generated:
        print(f"generado: {p.name}")


if __name__ == "__main__":
    main()
