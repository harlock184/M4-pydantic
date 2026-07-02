"""Parseo multimodal de contratos escaneados con GPT-4o Vision.

Responsabilidades de este módulo:
  1. Validar que el archivo existe y es realmente una imagen (magic bytes + extensión).
  2. Codificar la imagen en base64 como *data URL*.
  3. Llamar a GPT-4o en modo multimodal con un prompt que instruye TRANSCRIBIR el
     texto legal completo respetando cláusulas y secciones (no es un OCR ciego:
     el modelo entiende estructura, encabezados y numeración).
  4. Manejar de forma explícita los errores de API (timeouts, rate limits,
     conexión) y de encoding/lectura de archivo, con mensajes claros.

Verificado contra openai==2.44.0 (SDK v2): se usa
`OpenAI().chat.completions.create(...)` con contenido multimodal
`{"type": "image_url", "image_url": {"url": "data:..."}}`.
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    OpenAI,
    RateLimitError,
)

# Formatos soportados por GPT-4o Vision -> MIME type.
_SUPPORTED_EXTENSIONS: Dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

# Firmas binarias (magic bytes) para verificar que el contenido ES una imagen,
# no sólo que la extensión lo aparente.
_MAGIC_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)

DEFAULT_MODEL = "gpt-4o"
DEFAULT_TIMEOUT = 90.0  # segundos por request

# Prompt de transcripción: pide fidelidad estructural, no un resumen.
_TRANSCRIPTION_PROMPT = (
    "Eres un transcriptor legal experto. Se te entrega la imagen escaneada de "
    "un documento contractual. Transcribe SU TEXTO COMPLETO en español (o en el "
    "idioma original del documento), respetando fielmente la estructura legal:\n"
    "- Conserva la numeración y los títulos de cláusulas y secciones "
    "(p. ej. 'CLÁUSULA 4. PAGO', 'Sección 7.2').\n"
    "- Conserva el orden, los párrafos, listas y sangrías relevantes.\n"
    "- NO resumas, NO interpretes y NO omitas texto legal; transcribe literalmente.\n"
    "- Si una parte es ilegible, indícalo con '[ilegible]' en su lugar.\n"
    "Devuelve únicamente el texto transcrito, sin comentarios adicionales."
)


class ImageParserError(Exception):
    """Error base del parser de imágenes."""


class UnsupportedImageError(ImageParserError):
    """El archivo no existe, no es legible o no es una imagen soportada."""


class VisionAPIError(ImageParserError):
    """Falló la llamada multimodal a GPT-4o tras agotar los reintentos."""


@dataclass
class ParsedImage:
    """Resultado del parseo de una imagen: el texto y metadata para trazabilidad."""

    text: str
    model: str
    source_path: str
    latency_s: float
    usage: Dict[str, int] = field(default_factory=dict)


def get_openai_client(timeout: float = DEFAULT_TIMEOUT) -> OpenAI:
    """Crea un cliente OpenAI. Lee OPENAI_API_KEY del entorno.

    `max_retries=0` porque este módulo gestiona sus propios reintentos con
    backoff explícito (ver `extract_text_from_image`).
    """
    return OpenAI(timeout=timeout, max_retries=0)


def _detect_mime_type(image_path: Path) -> str:
    """Valida que el archivo existe y es una imagen soportada; devuelve su MIME.

    Combina firma binaria (fuente de verdad) con la extensión como respaldo.
    """
    if not image_path.exists():
        raise UnsupportedImageError(f"El archivo no existe: {image_path}")
    if not image_path.is_file():
        raise UnsupportedImageError(f"La ruta no es un archivo: {image_path}")

    try:
        header = image_path.read_bytes()[:16]
    except OSError as exc:
        raise UnsupportedImageError(f"No se pudo leer el archivo {image_path}: {exc}") from exc

    if not header:
        raise UnsupportedImageError(f"El archivo está vacío: {image_path}")

    # 1) Magic bytes (más fiable que la extensión).
    for signature, mime in _MAGIC_SIGNATURES:
        if header.startswith(signature):
            return mime
    # WEBP: "RIFF" .... "WEBP"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"

    # 2) Respaldo por extensión (p. ej. algunos JPEG con firmas atípicas).
    ext = image_path.suffix.lower()
    if ext in _SUPPORTED_EXTENSIONS:
        return _SUPPORTED_EXTENSIONS[ext]

    raise UnsupportedImageError(
        f"Formato no soportado para {image_path}. "
        f"Soportados: {', '.join(sorted(_SUPPORTED_EXTENSIONS))}."
    )


def encode_image_to_base64(image_path: str | Path) -> tuple[str, str]:
    """Codifica una imagen validada en base64 y devuelve (data_url, mime_type)."""
    path = Path(image_path)
    mime = _detect_mime_type(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise UnsupportedImageError(f"No se pudo leer el archivo {path}: {exc}") from exc

    try:
        b64 = base64.b64encode(raw).decode("ascii")
    except (ValueError, TypeError) as exc:  # encoding defensivo
        raise ImageParserError(f"Error al codificar en base64 {path}: {exc}") from exc

    data_url = f"data:{mime};base64,{b64}"
    return data_url, mime


def extract_text_from_image(
    image_path: str | Path,
    *,
    client: Optional[OpenAI] = None,
    model: str = DEFAULT_MODEL,
    max_retries: int = 3,
    prompt: str = _TRANSCRIPTION_PROMPT,
) -> ParsedImage:
    """Transcribe el texto de un contrato escaneado usando GPT-4o Vision.

    Args:
        image_path: ruta a la imagen del contrato.
        client: cliente OpenAI opcional (para inyección/tests). Si es None, se crea uno.
        model: modelo multimodal a usar (por defecto gpt-4o).
        max_retries: reintentos ante errores transitorios (timeouts/rate limit/conexión).
        prompt: instrucción de transcripción.

    Returns:
        ParsedImage con el texto transcrito y metadata (modelo, latencia, uso de tokens).

    Raises:
        UnsupportedImageError: archivo inexistente o no imagen.
        VisionAPIError: falla la API tras agotar reintentos.
    """
    data_url, _mime = encode_image_to_base64(image_path)
    client = client or get_openai_client()

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
            ],
        }
    ]

    last_exc: Optional[Exception] = None
    start = time.perf_counter()
    for attempt in range(1, max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0,  # transcripción determinista, no creativa
            )
            latency = time.perf_counter() - start
            text = (response.choices[0].message.content or "").strip()
            if not text:
                raise VisionAPIError(
                    f"GPT-4o devolvió texto vacío para {image_path}."
                )
            usage = {}
            if response.usage is not None:
                usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }
            return ParsedImage(
                text=text,
                model=model,
                source_path=str(image_path),
                latency_s=round(latency, 3),
                usage=usage,
            )
        except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
            # Errores transitorios -> backoff exponencial y reintento.
            last_exc = exc
            if attempt < max_retries:
                backoff = 2 ** (attempt - 1)  # 1s, 2s, 4s...
                time.sleep(backoff)
                continue
        except APIError as exc:
            # Error de API no transitorio (p. ej. 4xx): no tiene sentido reintentar.
            raise VisionAPIError(
                f"Error de la API de OpenAI al parsear {image_path}: {exc}"
            ) from exc

    raise VisionAPIError(
        f"No se pudo parsear {image_path} tras {max_retries} intentos. "
        f"Último error: {last_exc}"
    )
