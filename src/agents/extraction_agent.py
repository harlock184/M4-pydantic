"""Agente 2 del pipeline — ExtractionAgent (rol: Auditor Legal).

Segundo y último paso de la cadena fija. Recibe:
  - el MAPA DE ESTRUCTURA COMPARADA producido por el Agente 1 (Analista Senior),
  - los DOS textos completos (contrato original + enmienda).

Con ese contexto EXTRAE los cambios (adiciones / eliminaciones / modificaciones)
y devuelve un JSON validado contra `ContractChangeOutput` (Pydantic v2).

Handoff real: el prompt del Auditor incorpora el mapa del Analista para localizar
las correspondencias sin re-descubrir la estructura desde cero.

Construido con LangChain 1.x (LCEL) + validación explícita con `model_validate()`.
"""

from __future__ import annotations

import json
from typing import List, Optional

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable
from pydantic import ValidationError

from src.models import ContractChangeOutput

DEFAULT_MODEL = "gpt-4o"


class ExtractionError(Exception):
    """Error base del Agente Auditor."""


class ExtractionValidationError(ExtractionError):
    """El JSON del Auditor no cumple el esquema ContractChangeOutput."""


_SYSTEM_PROMPT = (
    "Eres un AUDITOR LEGAL riguroso y meticuloso. Tu trabajo es detectar, con "
    "precisión quirúrgica, TODOS los cambios entre un contrato original y su "
    "enmienda, clasificándolos como adiciones, eliminaciones o modificaciones.\n\n"
    "Trabajas apoyado en un MAPA DE ESTRUCTURA COMPARADA que un Analista Senior "
    "preparó para ti: ÚSALO para saber qué sección del original corresponde a "
    "cuál de la enmienda y dónde mirar. No repitas el trabajo de mapeo; "
    "concéntrate en los cambios de fondo.\n\n"
    "Debes devolver EXCLUSIVAMENTE un objeto JSON VÁLIDO, sin texto adicional ni "
    "markdown, con EXACTAMENTE estas tres claves:\n"
    '  - "sections_changed": lista de strings con las secciones/cláusulas afectadas '
    "(usa los identificadores reales de los documentos).\n"
    '  - "topics_touched": lista de strings con los temas legales tocados '
    "(p. ej. 'plazos de pago', 'penalizaciones', 'jurisdicción').\n"
    '  - "summary_of_the_change": string con un resumen ejecutivo claro de qué se '
    "añadió, eliminó o modificó y su implicación práctica.\n\n"
    "No incluyas claves adicionales. Si no hubo cambios en alguna categoría de "
    "lista, devuélvela vacía, pero el resumen nunca debe estar vacío."
)

_HUMAN_PROMPT = (
    "=== MAPA DE ESTRUCTURA COMPARADA (elaborado por el Analista Senior) ===\n"
    "{structure_map}\n\n"
    "=== CONTRATO ORIGINAL (A) ===\n{original_text}\n\n"
    "=== ENMIENDA (B) ===\n{amendment_text}\n\n"
    "Audita los cambios de (A) a (B) y responde ÚNICAMENTE con el objeto JSON "
    "de tres claves especificado."
)


class ExtractionAgent:
    """Agente 2: extrae y estructura los cambios legales (Auditor)."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        temperature: float = 0.0,
        llm: Optional[Runnable] = None,
    ) -> None:
        """Args:
        model: modelo de chat a usar.
        temperature: 0 por defecto (extracción determinista).
        llm: Runnable inyectable (para tests). Si es None se crea un ChatOpenAI
             con `response_format=json_object` para forzar salida JSON.
        """
        self.model = model
        if llm is None:
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(
                model=model,
                temperature=temperature,
                # Fuerza al modelo a devolver JSON bien formado.
                model_kwargs={"response_format": {"type": "json_object"}},
            )
        self._prompt = ChatPromptTemplate.from_messages(
            [("system", _SYSTEM_PROMPT), ("human", _HUMAN_PROMPT)]
        )
        self._chain: Runnable = self._prompt | llm | StrOutputParser()

    def run(
        self,
        structure_map: str,
        original_text: str,
        amendment_text: str,
        *,
        callbacks: Optional[List] = None,
    ) -> ContractChangeOutput:
        """Ejecuta el Auditor y devuelve un ContractChangeOutput validado.

        Args:
            structure_map: mapa del Agente 1 (handoff).
            original_text: texto del contrato original.
            amendment_text: texto de la enmienda.
            callbacks: callbacks de LangChain (p. ej. handler de Langfuse).

        Raises:
            ExtractionError: la respuesta del modelo no es JSON parseable.
            ExtractionValidationError: el JSON no cumple el esquema Pydantic.
        """
        if not structure_map or not structure_map.strip():
            raise ValueError("structure_map vacío: el Auditor requiere el mapa del Agente 1.")

        config = {"callbacks": callbacks} if callbacks else None
        raw_output = self._chain.invoke(
            {
                "structure_map": structure_map,
                "original_text": original_text,
                "amendment_text": amendment_text,
            },
            config=config,
        )
        return self._parse_and_validate(raw_output)

    @staticmethod
    def _parse_and_validate(raw_output: str) -> ContractChangeOutput:
        """Parsea el JSON crudo y lo valida con `ContractChangeOutput.model_validate()`.

        Convierte errores de JSON o de esquema en excepciones con mensajes claros.
        """
        text = (raw_output or "").strip()
        # Robustez: si el modelo envolvió el JSON en ```json ... ```, lo limpiamos.
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:]
            text = text.strip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ExtractionError(
                "El Auditor no devolvió JSON válido. "
                f"Error de parseo: {exc}. Salida recibida (recortada): {text[:300]!r}"
            ) from exc

        try:
            return ContractChangeOutput.model_validate(data)
        except ValidationError as exc:
            detalles = "; ".join(
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                for err in exc.errors()
            )
            raise ExtractionValidationError(
                "El JSON del Auditor no cumple el esquema ContractChangeOutput. "
                f"Problemas: {detalles}. Datos recibidos: {data!r}"
            ) from exc
