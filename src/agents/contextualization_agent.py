"""Agente 1 del pipeline — ContextualizationAgent (rol: Analista Legal Senior).

Primer paso de la cadena fija. Recibe los DOS textos ya parseados (contrato
original + enmienda) y produce un *mapa de estructura comparada*: qué secciones
existen en cada documento, cómo se corresponden y cuáles son exclusivas de uno.

IMPORTANTE: este agente NO extrae los cambios. Su único trabajo es construir
contexto de alto nivel que el Agente 2 (Auditor) usará para localizar y auditar
los cambios con precisión (handoff real).

Construido con LangChain 1.x (LCEL): `prompt | ChatOpenAI | StrOutputParser`.
"""

from __future__ import annotations

from typing import List, Optional

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable

DEFAULT_MODEL = "gpt-4o"

_SYSTEM_PROMPT = (
    "Eres un ANALISTA LEGAL SENIOR. Tu especialidad es leer contratos y mapear "
    "su arquitectura antes de que un auditor los revise en detalle.\n\n"
    "Se te entregan DOS documentos:\n"
    "  (A) el CONTRATO ORIGINAL\n"
    "  (B) su ENMIENDA (amendment)\n\n"
    "Tu tarea es construir un MAPA DE ESTRUCTURA COMPARADA. NO es tu trabajo "
    "extraer, listar ni resumir los cambios concretos: eso lo hará después el "
    "Auditor. Tú preparas el terreno.\n\n"
    "En tu mapa debes:\n"
    "  1. Enumerar las cláusulas/secciones de (A) y de (B) con su título y numeración.\n"
    "  2. Establecer las CORRESPONDENCIAS: qué sección de (A) equivale a cuál de (B),\n"
    "     aunque hayan cambiado de número o de título.\n"
    "  3. Señalar qué secciones existen SOLO en (A) (posible eliminación) y cuáles\n"
    "     SOLO en (B) (posible adición), sin afirmar aún el cambio.\n"
    "  4. Describir a alto nivel la organización general y el propósito de cada documento.\n\n"
    "Devuelve TEXTO ESTRUCTURADO y legible (encabezados y viñetas). No devuelvas JSON. "
    "No inventes secciones que no aparezcan en los textos."
)

_HUMAN_PROMPT = (
    "=== CONTRATO ORIGINAL (A) ===\n{original_text}\n\n"
    "=== ENMIENDA (B) ===\n{amendment_text}\n\n"
    "Construye ahora el MAPA DE ESTRUCTURA COMPARADA entre (A) y (B)."
)


class ContextualizationAgent:
    """Agente 1: contextualiza la estructura de ambos contratos (Analista Senior)."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        temperature: float = 0.2,
        llm: Optional[Runnable] = None,
    ) -> None:
        """Args:
        model: modelo de chat a usar.
        temperature: baja por defecto (análisis consistente, no creativo).
        llm: Runnable inyectable (para tests). Si es None se crea un ChatOpenAI.
        """
        self.model = model
        if llm is None:
            # Import diferido: sólo se necesita ChatOpenAI en ejecución real.
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(model=model, temperature=temperature)
        self._prompt = ChatPromptTemplate.from_messages(
            [("system", _SYSTEM_PROMPT), ("human", _HUMAN_PROMPT)]
        )
        # Cadena LCEL: prompt -> LLM -> texto plano.
        self._chain: Runnable = self._prompt | llm | StrOutputParser()

    def run(
        self,
        original_text: str,
        amendment_text: str,
        *,
        callbacks: Optional[List] = None,
    ) -> str:
        """Ejecuta el agente y devuelve el mapa de estructura comparada (texto).

        Args:
            original_text: texto transcrito del contrato original.
            amendment_text: texto transcrito de la enmienda.
            callbacks: callbacks de LangChain (p. ej. el handler de Langfuse) para
                trazar la generación LLM anidada bajo el span de este agente.
        """
        if not original_text or not original_text.strip():
            raise ValueError("original_text está vacío; no hay contrato que contextualizar.")
        if not amendment_text or not amendment_text.strip():
            raise ValueError("amendment_text está vacío; no hay enmienda que contextualizar.")

        config = {"callbacks": callbacks} if callbacks else None
        structure_map = self._chain.invoke(
            {"original_text": original_text, "amendment_text": amendment_text},
            config=config,
        )
        return structure_map.strip()
