"""LegalMove — Entry point del agente autónomo de comparación de contratos.

Pipeline FIJO de 2 agentes en cadena (sin orquestador, sin ramificaciones):

    contract-analysis (span raíz)
      ├── parse_original_contract      (GPT-4o Vision)
      ├── parse_amendment_contract     (GPT-4o Vision)
      ├── contextualization_agent      (Agente 1 · Analista Senior)
      └── extraction_agent             (Agente 2 · Auditor → JSON validado Pydantic)

Uso:
    python -m src.main <ruta_contrato_original> <ruta_enmienda>

Toda la ejecución se traza en Langfuse (v4, OpenTelemetry). Si las claves de
Langfuse no están configuradas, el pipeline se ejecuta igual sin trazabilidad.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from typing import Optional

from dotenv import load_dotenv

from src.agents.contextualization_agent import ContextualizationAgent
from src.agents.extraction_agent import ExtractionAgent
from src.image_parser import extract_text_from_image
from src.models import ContractChangeOutput

DEFAULT_MODEL = "gpt-4o"


def _log(msg: str) -> None:
    """Mensajes de progreso a stderr (stdout queda limpio para el JSON final)."""
    print(msg, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
#  Langfuse (trazabilidad) — verificado contra langfuse==4.12.0               #
# --------------------------------------------------------------------------- #
def setup_langfuse():
    """Inicializa el cliente Langfuse si las 3 claves están presentes.

    Devuelve el cliente `Langfuse` o `None` (deshabilita la trazabilidad sin
    romper el pipeline). Registra el cliente como singleton global, de modo que
    `CallbackHandler()` y `get_client()` lo encuentren.
    """
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    host = os.getenv("LANGFUSE_HOST")

    if not (public_key and secret_key and host):
        _log("⚠️  Langfuse no configurado (faltan claves). Se ejecuta SIN trazabilidad.")
        return None

    try:
        from langfuse import Langfuse

        client = Langfuse(public_key=public_key, secret_key=secret_key, host=host)
        if not client.auth_check():
            _log("⚠️  Langfuse: credenciales inválidas (auth_check falló). SIN trazabilidad.")
            return None
        _log(f"✅ Langfuse conectado ({host}).")
        return client
    except Exception as exc:  # red caída, host mal formado, etc.
        _log(f"⚠️  Langfuse no disponible ({exc}). Se ejecuta SIN trazabilidad.")
        return None


def _span(langfuse_client, name: str, **kwargs):
    """Devuelve un context manager de span, o un no-op si no hay Langfuse.

    Unifica el camino con y sin trazabilidad para que el pipeline sea idéntico.
    """
    if langfuse_client is None:
        return contextlib.nullcontext(None)
    return langfuse_client.start_as_current_observation(name=name, as_type="span", **kwargs)


def _make_langchain_callbacks(langfuse_client):
    """Callback de LangChain para anidar las generaciones LLM bajo el span activo."""
    if langfuse_client is None:
        return None
    try:
        from langfuse.langchain import CallbackHandler

        return [CallbackHandler()]
    except Exception as exc:
        _log(f"⚠️  No se pudo crear el CallbackHandler de Langfuse: {exc}")
        return None


# --------------------------------------------------------------------------- #
#  Pipeline principal                                                          #
# --------------------------------------------------------------------------- #
def run_pipeline(
    original_path: str,
    amendment_path: str,
    *,
    langfuse_client=None,
    model: str = DEFAULT_MODEL,
    contextualization_agent: Optional[ContextualizationAgent] = None,
    extraction_agent: Optional[ExtractionAgent] = None,
    parse_fn=extract_text_from_image,
) -> ContractChangeOutput:
    """Ejecuta el pipeline completo y devuelve el ContractChangeOutput validado.

    Los parámetros `*_agent` y `parse_fn` son inyectables para pruebas.
    """
    agent1 = contextualization_agent or ContextualizationAgent(model=model)
    agent2 = extraction_agent or ExtractionAgent(model=model)
    callbacks = _make_langchain_callbacks(langfuse_client)

    with _span(
        langfuse_client,
        "contract-analysis",
        input={"original_path": original_path, "amendment_path": amendment_path},
        metadata={"pipeline": "fixed-2-agent-chain", "model": model},
    ) as root:

        # --- Span 1: parseo del contrato original (Visión) ---
        _log(f"📄 Parseando contrato original: {original_path}")
        with _span(langfuse_client, "parse_original_contract",
                   input={"image_path": original_path}) as sp:
            parsed_original = parse_fn(original_path, model=model)
            if sp is not None:
                sp.update(
                    output=parsed_original.text,
                    metadata={
                        "model": parsed_original.model,
                        "latency_s": parsed_original.latency_s,
                        "usage": parsed_original.usage,
                        "char_count": len(parsed_original.text),
                    },
                )

        # --- Span 2: parseo de la enmienda (Visión) ---
        _log(f"📄 Parseando enmienda: {amendment_path}")
        with _span(langfuse_client, "parse_amendment_contract",
                   input={"image_path": amendment_path}) as sp:
            parsed_amendment = parse_fn(amendment_path, model=model)
            if sp is not None:
                sp.update(
                    output=parsed_amendment.text,
                    metadata={
                        "model": parsed_amendment.model,
                        "latency_s": parsed_amendment.latency_s,
                        "usage": parsed_amendment.usage,
                        "char_count": len(parsed_amendment.text),
                    },
                )

        # --- Span 3: Agente 1 (Analista Senior) construye el mapa ---
        _log("🧭 Agente 1 (Analista Senior): construyendo mapa de estructura comparada...")
        with _span(langfuse_client, "contextualization_agent",
                   input={"original_text": parsed_original.text,
                          "amendment_text": parsed_amendment.text}) as sp:
            t0 = time.perf_counter()
            structure_map = agent1.run(
                parsed_original.text, parsed_amendment.text, callbacks=callbacks
            )
            if sp is not None:
                sp.update(
                    output=structure_map,
                    metadata={"role": "Analista Senior", "model": agent1.model,
                              "latency_s": round(time.perf_counter() - t0, 3)},
                )

        # --- Span 4: Agente 2 (Auditor) extrae y valida los cambios ---
        _log("🔎 Agente 2 (Auditor): extrayendo cambios y validando con Pydantic...")
        with _span(langfuse_client, "extraction_agent",
                   input={"structure_map": structure_map,
                          "original_text": parsed_original.text,
                          "amendment_text": parsed_amendment.text}) as sp:
            t0 = time.perf_counter()
            result = agent2.run(
                structure_map, parsed_original.text, parsed_amendment.text,
                callbacks=callbacks,
            )
            if sp is not None:
                sp.update(
                    output=result.model_dump(),
                    metadata={"role": "Auditor", "model": agent2.model,
                              "latency_s": round(time.perf_counter() - t0, 3)},
                )

        if root is not None:
            root.update(output=result.model_dump())

    return result


def _parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="legalmove",
        description="Compara un contrato original con su enmienda y resume los cambios legales.",
    )
    parser.add_argument("original", help="Ruta a la imagen del contrato ORIGINAL.")
    parser.add_argument("amendment", help="Ruta a la imagen de la ENMIENDA.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Modelo GPT-4o a usar.")
    return parser.parse_args(argv)


def main(argv: Optional[list] = None) -> int:
    load_dotenv()
    args = _parse_args(argv)

    if not os.getenv("OPENAI_API_KEY"):
        _log("❌ Falta OPENAI_API_KEY. Copia .env.example a .env y añade tu clave.")
        return 2

    langfuse_client = setup_langfuse()
    try:
        result = run_pipeline(
            args.original, args.amendment,
            langfuse_client=langfuse_client, model=args.model,
        )
    except Exception as exc:
        _log(f"❌ El pipeline falló: {type(exc).__name__}: {exc}")
        return 1
    finally:
        # Asegura el envío de las trazas pendientes antes de salir.
        if langfuse_client is not None:
            langfuse_client.flush()

    # Resultado final validado -> JSON limpio a stdout.
    _log("✅ Análisis completado. Resultado validado con Pydantic:")
    print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
