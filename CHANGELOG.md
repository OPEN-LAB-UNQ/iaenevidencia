# Changelog metodologico y tecnico — IA en Evidencia

Cronologia de decisiones que afectan como se leen las metricas de verificabilidad.
Sigue el mismo principio que la Serie V1/V2: nada se borra, se corrige con nota visible.


## 2026-08-08 — Export limpio blindado

- Se agrega `scripts/create_clean_export.py` para generar zips compartibles sin `secrets/`, `.env*`, `backups/`, `.git`, `.venv`, caches, locks, `data/audit.jsonl` ni bases runtime vacias.
- Se agrega `tests/test_clean_export.py` para impedir regresiones del filtro de exportacion.
- Nota de seguridad: si algun zip anterior con `secrets/` o backups `.env` salio del servidor, conviene rotar la cuenta de servicio de Google Vertex y la clave de DeepSeek fuera del codigo.

## 2026-08-06 — Reclasificacion del 5 de agosto como calibracion V2

- El 5 de agosto pasa de ser el dia 1 de Serie 10 congelada a ser un segundo dia
  de calibracion del Metodo V2 (junto al 4 de agosto).
- Serie 10 congelada ahora corre del **6 al 15 de agosto de 2026** (se mantienen
  los 10 dias que le dan nombre a la serie).
- Cambio implementado en `verificador/web.py` (constantes `serie_v2_calibration_start`,
  `serie_v2_calibration_end`, `serie_v2_start`, `serie10_end`) y en
  `scripts/export_methodology_metrics.py` (metadata `serie_v2_calibracion`,
  `serie10_inicio`).
- No requiere migracion de base: el corte V1/V2 a nivel de datos (`db/method_v2_schema.sql`)
  sigue siendo `created_at <= 2026-08-03` sin cambios; la distincion calibracion/congelada
  es solo de presentacion.
- Se agregaron tests de regresion (`tests/test_serie10_dates.py`) para que las tres
  constantes de fecha (`serie_v2_start`, `serie10_end`, `serie10_days`) no puedan
  volver a desincronizarse en silencio.

## 2026-08-06 — Correccion del corte de fecha en export de metricas

- `export_methodology_metrics.py` sumaba TODA la tabla `iae_reports` /
  `iae_model_claims` sin filtro de fecha, a pesar de traer metadata
  `serie_v1_corte` / `serie_v2_inicio` decorativa.
- Sintoma: el export daba 72 reportes / 577 claims (35.9% verificabilidad) contra
  los 60 reportes / 322 claims (47.5%) que cita el preprint para la Serie V1 cerrada.
- Fix: se agrego `where r.created_at < timestamp '2026-08-04 00:00:00'` a las
  queries de `report_level` y `claim_level`, y un bloque `inventory` separado que
  muestra el total de TODA la base sin mezclarlo con el scope de V1.
- Confirmado en servidor: con el filtro aplicado, el export vuelve a dar
  322/153/10/169 (47.5%) agregado y 313/140/10/163 (44.7%) claim-level — coincide
  con el preprint.
- `v2_revisada` sigue siendo identico a `v1_claim_level` porque `veredicto_v2`
  todavia no tiene ninguna relectura efectiva — se documenta como calibracion en
  curso, no como recalculo ya ejecutado.
- Commit en servidor: `6e406b4 Corrige corte de metricas metodologicas V1`.

## 2026-07-25 — Reinicio de linea base a 5 modelos

- Ver `data/archive/politica_series_modelos_manifest.json` (no incluido en este
  zip de codigo). La serie historica de 3 modelos (ChatGPT, Claude, Gemini) queda
  conservada como comparacion legacy; desde esta fecha las alertas, la campana UNQ
  y los reportes nuevos trabajan con 5 modelos (+ Llama/Ollama, DeepSeek).
- Hubo un intento fallido el mismo dia por variables de entorno no actualizadas
  (ver carpeta `reports_intento1_env_no_actualizado` en el archivo de datos).

## 2026-07-20 — DeepSeek corregido a deepseek-v4-flash

- Reinicio de linea base, historial previo archivado
  (`data/archive/alertas_pre_5modelos_20260720_220539/`).

## Confirmado — proteccion contra corridas concurrentes

- `data/alert_runner.lock` no lo crea ni lee `scripts/alert_runner.py`: lo gestiona systemd con `flock -n` en `/etc/systemd/system/verificador-alerts.service`.
- La corrida diaria usa `ExecStart=/usr/bin/flock -n /home/verificador/data/alert_runner.lock /home/verificador/.venv/bin/python /home/verificador/scripts/alert_runner.py --force`, por lo que una segunda ejecucion concurrente falla en vez de pisar la medicion.
