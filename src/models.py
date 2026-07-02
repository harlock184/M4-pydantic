"""Modelos Pydantic para el output estructurado de LegalMove.

Verificado contra Pydantic v2 (2.13.4): se usa `Field(..., description=...)`,
`ConfigDict` y, aguas arriba, `model_validate()` / `model_dump()`.
"""

from __future__ import annotations

from typing import List

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ContractChangeOutput(BaseModel):
    """Resultado final del pipeline: los cambios legales detectados entre el
    contrato original y su enmienda.

    Este es el contrato de datos que produce el Agente 2 (Auditor) y que se
    valida con `ContractChangeOutput.model_validate(...)` antes de devolverlo.
    """

    # `extra="forbid"` hace que el modelo rechace claves inesperadas del LLM,
    # forzando al Auditor a ceñirse exactamente al esquema pactado.
    model_config = ConfigDict(extra="forbid")

    sections_changed: List[str] = Field(
        ...,
        description=(
            "Lista de las secciones o cláusulas del contrato que fueron "
            "afectadas por la enmienda (p. ej. 'Cláusula 4 - Pago', "
            "'Sección 7.2 - Confidencialidad'). Puede estar vacía si no hubo "
            "cambios estructurales, pero debe reflejar identificadores concretos "
            "de sección tal como aparecen en los documentos."
        ),
    )

    topics_touched: List[str] = Field(
        ...,
        description=(
            "Lista de los temas o materias legales tocados por los cambios "
            "(p. ej. 'plazos de pago', 'penalizaciones', 'jurisdicción', "
            "'confidencialidad'). Describe el 'qué' conceptual, no la ubicación."
        ),
    )

    summary_of_the_change: str = Field(
        ...,
        min_length=1,
        description=(
            "Resumen ejecutivo, en prosa clara, de los cambios legales "
            "introducidos por la enmienda respecto al contrato original: "
            "qué se añadió, qué se eliminó y qué se modificó, y su implicación "
            "práctica. Redactado para que un abogado lo entienda de un vistazo."
        ),
    )

    @field_validator("sections_changed", "topics_touched")
    @classmethod
    def _clean_string_list(cls, values: List[str]) -> List[str]:
        """Normaliza las listas: descarta entradas vacías y espacios sobrantes.

        Evita que el LLM ensucie el output con strings vacíos o con padding.
        """
        return [item.strip() for item in values if isinstance(item, str) and item.strip()]

    @field_validator("summary_of_the_change")
    @classmethod
    def _strip_summary(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("summary_of_the_change no puede estar vacío.")
        return cleaned
