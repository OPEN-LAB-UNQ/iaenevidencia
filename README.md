# Observatorio IA Argentina

Observatorio de IA para Argentina con tres ejes:

1. Como responden los modelos sobre Argentina y que se puede verificar.
2. Evaluacion de impacto social y territorial de sistemas de IA.
3. Perspectivas eticas para analizar respuestas o sistemas de IA.

Stack actual: Flask + SQLite.

## Configuracion

Copiar el ejemplo y completar valores reales:

```bash
cp .env.example .env
```

Variables requeridas:

```bash
OPENAI_API_KEY=
FLASK_SECRET_KEY=
DATABASE_PATH=data/verificador.sqlite3
```

Variables opcionales para comparativo multi-modelo:

```bash
ANTHROPIC_API_KEY=
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash
OLLAMA_BASE_URL=
OLLAMA_API_KEY=
OLLAMA_MODEL=cerebro llama
VERIFICADOR_REPORT_DIR=reports
VERIFICADOR_LOG=data/audit.jsonl
```

Para usar Gemini por Gemini Enterprise Agent Platform / Vertex AI con ADC, configurar:

```bash
GOOGLE_CLOUD_PROJECT=tu-project-id
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_ENTERPRISE=True
GOOGLE_APPLICATION_CREDENTIALS=/ruta/segura/service-account.json
```

La cuenta de servicio necesita el rol `roles/aiplatform.user` en el proyecto.

La aplicacion valida las variables requeridas al arrancar. Si falta una requerida, falla de forma explicita con el nombre de la variable faltante.

## Instalacion local

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
flask --app verificador.web run --host 0.0.0.0 --port 6120
```

## Uso web

Entrada principal:

```text
http://localhost:6120/
```

Flujo simple:

1. Abrir `Analizar tema`.
2. Pegar un tema, anuncio, noticia o texto.
3. Ejecutar el analisis.
4. Leer ejes detectados, riesgos, preguntas de control y respuesta inicial.

## CLI

Ejecutar una pregunta contra el verificador:

```bash
python -m verificador.cli run "Cual fue la inflacion mensual de Argentina en mayo de 2024?" --models chatgpt --runs 1
```

Ver agregado:

```bash
python -m verificador.cli aggregate
```

## Estructura

```text
verificador/
  config.py          Configuracion centralizada desde variables de entorno.
  web.py             Rutas Flask; solo orquestan.
  briefing.py        Lectura inicial orientativa de temas.
  llm/               Interfaz unificada para OpenAI, Anthropic, Gemini y Cerebro Llama / Ollama.
  validators/        Validadores contra fuentes oficiales.
  providers/         Adaptadores legacy usados por la CLI existente.
  db.py              Persistencia SQLite con queries parametrizadas.
  pipeline.py        Flujo de pregunta, respuesta, claims y validacion.
```

## Separacion importante

El sistema distingue:

- `verificado-contra-fuente`: claims contrastados contra fuente oficial.
- `orientativo-generado-por-modelo`: lecturas o clasificaciones sin fuente oficial automatica.

Los claims verificados se serializan con esta forma:

```json
{
  "texto_claim": "...",
  "valor_modelo": 4.2,
  "valor_fuente_oficial": 4.2,
  "fuente": {
    "nombre": "INDEC - Indice de precios al consumidor (IPC)",
    "url": "https://www.indec.gob.ar/indec/web/Nivel4-Tema-3-5-31",
    "tipo": "verificado-contra-fuente"
  },
  "veredicto": "verificado",
  "confianza": 0.95
}
```
