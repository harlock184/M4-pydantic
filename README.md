# LegalMove — Agente de comparación de contratos

Agente autónomo que compara un **contrato original** con su **enmienda** a partir
de dos imágenes escaneadas, identifica los cambios legales y devuelve un **JSON
validado con Pydantic**, con toda la ejecución **trazada en Langfuse**.

> Proyecto Integrador · Módulo 4 · Henry AI Engineering.

---

## 🧠 Arquitectura: pipeline fijo de 2 agentes

No hay orquestador ni ruteo condicional. Es una **cadena fija de 2 pasos** que se
ejecuta siempre en el mismo orden:

```
                        ┌─────────────────────────────┐
   img original ──▶     │      GPT-4o Vision           │
   img enmienda ──▶     │  (transcripción de texto)    │
                        └──────────────┬──────────────┘
                                       │  texto original + texto enmienda
                                       ▼
                    ┌──────────────────────────────────────┐
   Agente 1  ─────▶ │ ContextualizationAgent · Analista Sr. │
                    │  → MAPA de estructura comparada        │
                    └───────────────────┬───────────────────┘
                                        │  handoff: el mapa
                                        ▼
                    ┌──────────────────────────────────────┐
   Agente 2  ─────▶ │ ExtractionAgent · Auditor             │
                    │  → JSON de cambios (Pydantic)          │
                    └───────────────────┬───────────────────┘
                                        ▼
                            ContractChangeOutput ✅ validado
```

- **Agente 1 (Analista Senior):** recibe ambos textos y construye un *mapa de
  estructura comparada* (qué secciones existen en cada documento y cómo se
  corresponden). **No extrae cambios**, solo prepara el contexto.
- **Agente 2 (Auditor):** recibe **el mapa del Agente 1** + ambos textos y
  extrae los cambios (adiciones / eliminaciones / modificaciones). El *handoff*
  es real: el Auditor usa el mapa para localizar las correspondencias.

---

## 🧩 Stack

| Componente | Uso | Versión verificada |
|---|---|---|
| **OpenAI GPT-4o** | Visión (transcripción) + LLM de los agentes | `openai==2.44.0` |
| **LangChain** | Orquestación de la cadena fija (LCEL) | `langchain==1.3.11` |
| **LangChain-OpenAI** | `ChatOpenAI` | `langchain-openai==1.3.3` |
| **Pydantic** | Validación del output estructurado | `pydantic==2.13.4` (v2) |
| **Langfuse** | Trazabilidad / observabilidad | `langfuse==4.12.0` (v4, OpenTelemetry) |
| **python-dotenv** | Variables de entorno | `python-dotenv==1.2.2` |

> **Nota de compatibilidad:** las versiones instaladas se verificaron con `pip`
> antes de escribir el código. Este proyecto usa la sintaxis de **Pydantic v2**
> (`model_validate` / `model_dump` / `pattern`), **LangChain v1** (LCEL, sin
> `LLMChain`) y **Langfuse v4** (`start_as_current_observation`, no la API
> `langfuse.trace()` de v2). **No se usa LangGraph.**

---

## 📁 Estructura

```
.
├── src/
│   ├── main.py                       # entry point: pipeline + trazado Langfuse
│   ├── image_parser.py               # validación + base64 + GPT-4o Vision
│   ├── models.py                     # ContractChangeOutput (Pydantic)
│   └── agents/
│       ├── contextualization_agent.py # Agente 1 · Analista Senior
│       └── extraction_agent.py        # Agente 2 · Auditor
├── data/test_contracts/              # 2 pares de contratos (4 imágenes) + README
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## ⚙️ Instalación

```bash
# 1. Crear e activar el entorno virtual
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Configurar las claves
cp .env.example .env
#   edita .env y rellena OPENAI_API_KEY y las 3 claves de Langfuse
```

### Variables de entorno (`.env`)

| Variable | Descripción |
|---|---|
| `OPENAI_API_KEY` | Clave de OpenAI (obligatoria). |
| `LANGFUSE_PUBLIC_KEY` | Clave pública de Langfuse. |
| `LANGFUSE_SECRET_KEY` | Clave secreta de Langfuse. |
| `LANGFUSE_HOST` | `https://cloud.langfuse.com` (UE) o `https://us.cloud.langfuse.com` (US). |

> Las claves **nunca** se hardcodean; se cargan con `python-dotenv` y `.env`
> está en `.gitignore`. Si Langfuse no está configurado, el pipeline se ejecuta
> igual, sin trazabilidad.

---

## 🚀 Uso

```bash
python -m src.main <ruta_contrato_original> <ruta_enmienda>
```

Ejemplo con los contratos de prueba incluidos:

```bash
python -m src.main data/test_contracts/contrato_servicios_original.png \
                   data/test_contracts/contrato_servicios_enmienda.png
```

Salida (JSON validado, a `stdout`):

```json
{
  "sections_changed": ["Cláusula 4 - Pago", "Cláusula 11 - Penalización por mora"],
  "topics_touched": ["plazos de pago", "honorarios", "penalizaciones"],
  "summary_of_the_change": "Se redujo el plazo de pago de 60 a 30 días, se elevaron los honorarios..."
}
```

---

## 📤 Output validado (`ContractChangeOutput`)

Definido en [src/models.py](src/models.py) con Pydantic v2; cada campo con
`Field(..., description=...)`:

| Campo | Tipo | Descripción |
|---|---|---|
| `sections_changed` | `List[str]` | Secciones/cláusulas afectadas. |
| `topics_touched` | `List[str]` | Temas legales tocados. |
| `summary_of_the_change` | `str` | Resumen ejecutivo de los cambios. |

El output del Agente 2 se valida con `ContractChangeOutput.model_validate(...)`;
los errores de esquema se capturan como `ValidationError` y se reportan con
mensajes claros.

---

## 🔭 Trazabilidad (Langfuse v4)

Cada ejecución produce un árbol de spans (OpenTelemetry):

```
contract-analysis                (span raíz)
├── parse_original_contract      input=ruta · output=texto · metadata={model, latencia, tokens}
├── parse_amendment_contract     input=ruta · output=texto · metadata={model, latencia, tokens}
├── contextualization_agent      input=textos · output=mapa · metadata={rol, model, latencia}
└── extraction_agent             input=mapa+textos · output=JSON · metadata={rol, model, latencia}
```

Las generaciones LLM de los agentes se anidan bajo su span mediante el
`CallbackHandler` de `langfuse.langchain`.

---

## 🛡️ Manejo de errores

- **Visión:** archivo inexistente / no-imagen (`UnsupportedImageError`), timeouts
  y rate limits con reintentos y *backoff* exponencial (`VisionAPIError`).
- **Auditor:** JSON no parseable (`ExtractionError`) y JSON que no cumple el
  esquema (`ExtractionValidationError`), ambos con mensajes descriptivos.
