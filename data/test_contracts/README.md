# Contratos de prueba

Dos pares de "contratos escaneados" (4 imágenes PNG) para probar el pipeline de
LegalMove de punta a punta. Cada par consiste en un **contrato original** y su
**enmienda**, con cambios legales deliberados para que el Auditor tenga algo real
que extraer.

## Archivos

| Par | Original | Enmienda |
|-----|----------|----------|
| 1 · Servicios | `contrato_servicios_original.png` | `contrato_servicios_enmienda.png` |
| 2 · Arrendamiento | `contrato_arrendamiento_original.png` | `contrato_arrendamiento_enmienda.png` |

## Cambios esperados (verdad de referencia)

### Par 1 — Contrato de Prestación de Servicios
- **Cláusula 2 (Duración):** 12 → **24 meses** (modificación).
- **Cláusula 4 (Pago):** €5.000 → **€5.500/mes** y plazo 60 → **30 días** (modificación).
- **Cláusula 7 (Confidencialidad):** 2 → **5 años** (modificación).
- **Cláusula 9 (Jurisdicción):** tribunales de Madrid → **arbitraje** (modificación).
- **Cláusula 11 (Penalización por mora):** interés del 1,5% mensual (**adición**).

### Par 2 — Contrato de Arrendamiento de Vivienda
- **Cláusula 3 (Renta):** €1.000 → **€1.100/mes** (+10%) (modificación).
- **Cláusula 4 (Plazo):** 12 → **24 meses** (modificación).
- **Cláusula 5 (Fianza):** 1 → **2 mensualidades** (modificación).
- **Cláusula 8 (Mascotas):** prohibidas → **permitidas hasta 15 kg** (modificación).
- **Cláusula 10 (Actualización por IPC):** nueva actualización anual (**adición**).

## Uso

```bash
# Par 1
python -m src.main data/test_contracts/contrato_servicios_original.png \
                   data/test_contracts/contrato_servicios_enmienda.png

# Par 2
python -m src.main data/test_contracts/contrato_arrendamiento_original.png \
                   data/test_contracts/contrato_arrendamiento_enmienda.png
```

## Regenerar las imágenes

Las imágenes se generan con `generate_samples.py`, que usa **Pillow**.

> ⚠️ Pillow es una dependencia **solo de desarrollo** (generar estos fixtures).
> NO forma parte de `requirements.txt` ni es necesaria para ejecutar LegalMove.

```bash
pip install Pillow
python data/test_contracts/generate_samples.py
```
