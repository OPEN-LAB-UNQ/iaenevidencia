# IA en Evidencia

Herramienta para analizar un tema publico argentino en tres capas:

1. Comparar respuestas de ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek.
2. Verificar claims con fuentes publicas argentinas cuando hay dato comparable.
3. Evaluar impacto etico, social, laboral o territorial con una perspectiva declarada.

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
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
OLLAMA_BASE_URL=
OLLAMA_API_KEY=
OLLAMA_MODEL=iaenevidencia-local:latest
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


## Export limpio

Para generar zips compartibles usar siempre el script seguro:

```bash
python scripts/create_clean_export.py --output /tmp/ia-en-evidencia-programa-limpio-$(date +%F).zip
```

El export excluye `secrets/`, `.env*`, `backups/`, `.git`, `.venv`, caches, locks, `data/audit.jsonl` y bases vacias/runtime. Si un archivo sensible pasa el filtro, el script aborta antes de crear el zip.

## Instalacion local

Requiere Python 3.10 o superior.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
flask --app verificador.web run --host 0.0.0.0 --port 6120
```

### Purga diaria de registros

El aviso de privacidad dice que los registros de visitas se conservan 30 dias. Eso solo se cumple si cada instalacion programa la purga diaria. Por ejemplo, con `crontab -e` y el usuario que ejecuta la aplicacion:

```cron
10 5 * * * cd /ruta/de/la/aplicacion && .venv/bin/python scripts/purgar_registros.py
```

El script espera los registros en `data/`; si estan en otra carpeta, pasarla como argumento. La purga no alcanza a los registros del servidor web ni a las copias de seguridad.

## Uso web

Entrada principal:

```text
http://localhost:6120/
```

Flujo simple:

1. Abrir `Analizar tema`.
2. Pegar un tema, anuncio, noticia o texto.
3. Ejecutar el analisis con tres capas.
4. Leer comparacion de modelos, contraste con fuentes, riesgos, preguntas de control y reporte descargable.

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
  llm/               Interfaz unificada para OpenAI, Anthropic, Gemini, DeepSeek y Llama ejecutado via Ollama.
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

## Alcance territorial

El sitio que operamos se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, el resto de Europa ni Estados Unidos. El código es abierto y puede descargarse desde cualquier lugar.

Quien descarga, instala o usa este programa por su cuenta, sea una persona o una institución, es responsable de su instalación, de los datos personales que trate y de cumplir las normas de su país. Ni los autores, ni OPEN LAB, ni la Universidad Nacional de Quilmes operan esas instalaciones, acceden a sus datos ni responden por ellas.

## Contacto y firma de revisiones

Cada instalación define `IAEV_CONTACT_EMAIL`, `IAEV_CONTACT_EMAIL_2` e `IAEV_REVIEWER_NAME` en su `.env`.

## Licencia

Código publicado con licencia [MIT](LICENSE). Esta licencia vale también para las versiones anteriores de este repositorio, publicadas antes de que se incorporara el archivo `LICENSE`.
