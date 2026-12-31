## 2026-12-31 — Registros mínimos, avisos de IA y de privacidad

Los registros guardan la IP recortada y un código diario, sin navegador ni página de origen. Se borran a los 30 días (`scripts/purgar_registros.py`); antes se guardan en `data/registros_resumen.json` los reportes automáticos y los totales de descargas. Cookie de sesión: 30 días. Página `/privacidad` y aviso de IA bajo el formulario. Los reportes, las afirmaciones y las series no cambian.

## 2026-12-31 — Textos legales y contacto configurable

El pie de todas las páginas y el README dicen dónde se ofrece el servicio. Los correos de contacto y la firma de las revisiones pasan a configurarse en `.env`. "cuatro IA" pasa a "cinco IA". Los créditos de autoría no cambian.


## 2026-12-26 — IPC del INDEC actualizado hasta octubre de 2026

El test de frescura fallaba: la serie terminaba en 2026-08. Se agregan **2026-09**
(mensual 1,9; interanual 33,4) y **2026-10** (mensual 2,2; interanual 33,1),
tomados de la API de datos.gob.ar. Ningún reporte ni veredicto guardado cambia.

`scripts/update_indec_series.py` abortó porque la API da 55,8 de interanual para
2019-04 y el archivo tiene 55,7. Los dos meses se agregaron a mano y el valor
histórico **no se tocó**. Queda pendiente revisarlo; mientras tanto el script
va a seguir abortando.

Verificado: 263 tests en verde (copia temporal); servicio reiniciado y `/health`
en 200. Copia previa: `backups/data_sources.py.before_ipc_update_20261226`.


## 2026-10-19 — Crédito institucional: producto de Open Lab

Mismo criterio que Rizoma ("Producto desarrollado desde Open Lab"), con los dos
impulsores del proyecto:

- Descripción de la página (`meta description`): "... Producto de Open Lab."
- Portada: nota "Producto desarrollado desde Open Lab, con Maximiliano Perez y
  Enrique Alvarez Paz."
- "Sobre el proyecto": bloque "Origen institucional".
- "Contacto": la referencia sugerida pasa a "Producto de Open Lab, impulsado
  por Maximiliano Perez y Enrique Alvarez Paz".
- Pie nuevo en todas las páginas: "IA en Evidencia · Producto de Open Lab, con
  Maximiliano Perez y Enrique Alvarez Paz."

Sin cambios de datos. 263 tests en verde. Copia previa:
`backups/web.py.before_openlab_*`.

## 2026-10-17 — Etapas 2 y 3 de la revisión: validador y tildes en la interfaz

Ningún reporte guardado se recalcula. Los veredictos de V6 quedan como están:
los casos que motivaron estas reglas son, justamente, los errores del
verificador que documenta la ponencia.

### Etapa 2: validador (solo corridas nuevas)

- **Subocupación demandante y no demandante** (`validators/eph.py`). Si el
  claim habla de un componente ("demandante", "no demandante", "demanda
  activa", "demandan más horas"), ya no se compara contra la subocupación
  total: queda `sin_dato` / `indicador_no_equivalente`, va a revisión humana y
  la explicación muestra el total como referencia. Si el claim aclara
  "demandantes y no demandantes" o "total", se sigue verificando contra el
  total. Decisión: derivar a revisión; cargar las series oficiales de
  demandante y no demandante queda como mejora posterior.
- **Claims compuestos** (`claim_quality.py`). Un claim con dos o más
  porcentajes distintos no queda `verificado` si la regla comprobó solo uno:
  pasa a `sin_dato` / `verificacion_parcial`, con tag
  `verificacion_parcial_no_generalizable`, y va a revisión.
- `tests/test_etapa2_validador.py`: 8 casos con los ejemplos reales de V6
  (8,1% demandante del 2T-2024; 10,6% "demanda activa" del 3T-2024;
  compuesto 7,7% + 11,2% del 1T-2024; y los que deben seguir verificándose).

### Etapa 3: tildes en la interfaz

- 377 correcciones en el texto visible de `web.py` (Método, Revisión, Guía,
  análisis, público, verificación, metodológico, etc.), más el menú y los
  títulos de página. El script edita solo texto entre etiquetas dentro de las
  cadenas que contienen HTML, nunca expresiones `{...}`, atributos, URLs,
  `<script>` ni `<style>`; y verifica por AST que el código no cambió fuera
  del contenido de las cadenas.
- No se tocan, a propósito: los temas guardados de V6 y los textos de
  reportes viejos (son datos), ni las consultas de ejemplo que se envían a
  los modelos.
- `tests/test_alerts.py` actualizado ("todavía").

Verificado: 263 tests en verde (como `verificador`); diez páginas
principales renderizadas con datos reales y en vivo por HTTPS. Copias
previas: `backups/eph.py.before_etapa2_*`,
`backups/claim_quality.py.before_etapa2_*`,
`backups/web.py.before_etapa3_tildes_*`.

## 2026-10-17 — Etapa 1 de la revisión del video y la ponencia: rótulos y transparencia

Ningún reporte, revisión ni veredicto guardado cambia. Todo se resuelve al
mostrar las páginas; los JSON descargables quedan intactos.

- **Verificados exactos y dentro de la tolerancia.** "Verificados estrictos"
  pasa a "Verificados" en toda la app y, donde hay claims, se muestra el
  desglose. En V6: **181 = 173 exactos + 8 dentro de la tolerancia de
  ±0,15 p.p.** (tolerancia fijada en `PREREGISTRO_V6.md`, que ya distinguía
  `coincidencia_exacta` de `coincidencia_dentro_tolerancia`). La ponencia
  entregada presenta los 181 como "verificados estrictos": se agrega una nota
  visible en `/serie10` en lugar de recalcular nada.
- **Trazabilidad.** Si el veredicto es aproximado, dice "Dentro de la
  tolerancia definida (±0,15 p.p.) respecto de ..." con el valor del modelo,
  en vez de "Coincide". En informalidad nombra el indicador comparado
  (asalariados sin descuento jubilatorio, que no equivale a toda la
  informalidad).
- **Historial.** Las tarjetas que contaban reportes se rotulan como reportes
  ("Reportes con refutaciones": al menos una afirmación refutada) y se agregan
  los totales por afirmación. "Pendiente" ahora cuenta claims marcados sin
  revisión guardada: en V6, 0 pendientes y 42 reportes con revisión completa.
  Las notas guardadas se marcan "Revisado por persona (asistida por IA)".
- **Indicadores.** "Verificabilidad" pasa a "Verificado sobre detectado". El
  reporte ejecutivo explica Escala A–E, Índice público, Calidad (rasgos
  formales; no mide si los datos son correctos) y Cobertura. Los porcentajes
  de la trazabilidad llevan leyenda: confianza asignada por la regla, no es
  una probabilidad estadística.
- **Modelos.** Cada bloque de claims muestra el modelo exacto, por ejemplo
  "DeepSeek (deepseek-chat)".
- **Alertas.** "Correcciones" pasa a "Cambios en respuestas y fuentes"; se
  habla de corrección solo si se verificó que el error anterior desapareció.
- Se corrigen textos duplicados ("estricto(s) estricto(s)"). Los resúmenes
  guardados en reportes viejos con el rótulo anterior se ajustan al mostrarse.
- Verificado: 255 tests en verde (como `verificador`); `/serie10`,
  `/historial`, `/alertas` y un reporte V6 renderizados con datos reales.
  Copia previa: `backups/web.py.before_etapa1_rotulos_*`.

Pendiente: Etapa 2 (validador: subocupación demandante, claims compuestos;
solo corridas nuevas) y Etapa 3 (tildes en la interfaz).

## 2026-10-13 — La app web deja de correr como root

Sin ventana activa. Ningún reporte, revisión ni veredicto cambia.

- `verificador.service` corre ahora como el usuario de sistema
  **`verificador`** (sin shell), mediante el drop-in
  `/etc/systemd/system/verificador.service.d/no-root.conf`, con
  `NoNewPrivileges`, `PrivateTmp` y `ProtectSystem=full`. El archivo
  original del servicio no se modificó.
- Permisos: `data/` pasa a `verificador:verificador`. El código, `.env` y
  `secrets/` siguen siendo de root, con lectura para el grupo
  `verificador`: la app ya no puede modificar su propio código.
- `verificador-alerts.service` sigue como root, porque
  `refresh_postgres.sh` usa `runuser -u postgres`. Un drop-in
  (`data-owner.conf`) le devuelve `data/` a `verificador` al terminar.
  `verificador-backup` no cambia.
- Verificado tras el reinicio: master y workers como `verificador`;
  `/health`, `/`, `/serie10`, `/alertas` y `/revision-humana` responden 200;
  401 sin clave; escritura en `data/` correcta; `POST /alertas` sin clave
  de revisor sigue en 403; el runner de alertas termina en `success`; sin
  errores de permisos en el journal.
- Respaldo de units y permisos previos: `backups/no_root_20261013_163923/`.
  Para revertir: borrar el drop-in, `systemctl daemon-reload` y reiniciar.

## 2026-10-11 — Crear alertas exige clave de revisor; fe de erratas actualizada

- `POST /alertas` requiere la clave de revisor (la de `/revision-humana`).
  La clave de lectura del sitio figura en la ponencia y cada alerta activa
  dispara corridas periódicas contra modelos pagos. Sin clave: 403, no se
  guarda nada y queda `alert.rejected` en la superbitácora (commit `100dc9b`).
- Fe de erratas de `/serie10`: aclara que la versión reenviada de la ponencia
  (02/10/2026) incorpora el 19% y que el resumen presentado conserva el 10%.

## 2026-10-02 — Cierra pendientes de la revisión del 20/09: datasets, identidad de Ollama y capa de serie en PostgreSQL

Sin ventana activa. Ningún reporte, revisión humana ni veredicto almacenado
cambia. Todo desplegado hoy con reinicio de `verificador.service`; suite:
281 tests en verde.

### Datasets oficiales actualizados

- **EPH** (`scripts/update_eph_series.py`, API de series de datos.gob.ar,
  INDEC): se agrega **2026-Q2** a las cinco series. Actividad 48,9, empleo
  45,0, desocupación 7,9, subocupación 11,5, asalariados sin descuento
  jubilatorio 37,9. El test de frescura (`test_dataset_freshness`) había
  empezado a fallar por calendario el 01/10: la serie terminaba en 2026-Q1,
  2,3 trimestres atrás.
- **IPC** (`scripts/update_indec_series.py`): se agrega **2026-08**
  (mensual 1,7; interanual 33,5). Último período cargado: 2026-07 → 2026-08.
- Ambos scripts abortan si la API contradice un valor ya cargado; no hubo
  contradicciones. Copia previa:
  `backups/data_sources.py.before_eph_ipc_update_20261002`.

### Identidad real del modelo local (Ollama)

Consultado el endpoint con `/api/show`: el tag `iaenevidencia-local:latest`
es **`llama3.2:3b`, familia Llama, 3,2 B de parámetros, cuantización
Q4_K_M**. Hasta hoy los reportes guardaban el rótulo genérico "Llama/Ollama"
(`verificador/web.py` lo forzaba) y el tag no quedaba registrado.

- Los reportes nuevos guardan `model = <tag>` y un campo nuevo
  `model_base` con el modelo base, tomado de la variable
  `OLLAMA_MODEL_BASE` (agregada a `.env` y `.env.example`).
- Los reportes históricos no se tocan. Para todas las series hasta V6, el
  modelo local fue este mismo tag; la identidad `llama3.2:3b Q4_K_M` vale
  como dato reconstruido hoy, no como registro contemporáneo.
- La ponencia para reenvío nombra ahora los cinco modelos exactos.

### PostgreSQL: etiqueta de serie, revisiones humanas de V6 y vistas

Cierra los tres puntos que quedaron abiertos el 20/09.

- **`iae_reports.serie` e `iae_model_claims.serie`** llevan la etiqueta del
  JSON (`sin_etiqueta`, `V1-cierre`, `V2-serie10`, `V3-ventana-limpia`,
  `V4-control-humano-integrado`, `V5-preregistrada`, `V6-preregistrada`). La
  escribe el importador desde el archivo en disco: `raw->>'metodo_version'`
  no sirve porque `method_v2_schema.sql` lo pisa con V1/V2 en cada refresh.
  `metodo_version` (V1/V2) no cambia de significado.
- **`iae_human_reviews_jsonl`**: espejo fiel de `data/human_reviews.jsonl`,
  una fila por línea (1.283), con `claim_id` resuelto por posición (0 sin
  resolver) y sin mapear el vocabulario humano a `veredicto_v2`.
  `iae_human_claim_reviews` (método V2, 858 filas) no se toca. Vista
  `iae_v_human_review_vigente` (última línea por claim: 1.273) y
  `iae_v_serie_summary` (por serie: reportes, claims por veredicto y
  cobertura de revisión humana; V6: 42 / 669 / 565).
- **Vistas filtran `estado_archivo is null`**: `iae_v_report_metrics`,
  `iae_v_model_coverage`, `iae_v_presentation_summary`,
  `iae_v_report_metrics_v1_v2`, `iae_v_presentation_summary_v1_v2`. Los 18
  reportes del reset de V4 (ahora con `serie =
  'V4-control-humano-integrado'`) siguen en la base pero fuera de todo
  agregado. El resumen que imprime `refresh_postgres.sh` pasa de 231 a 213
  reportes.
- Nuevo `db/serie_schema.sql` y `scripts/import_human_reviews_jsonl.py`,
  encadenados al final de `scripts/refresh_postgres.sh`. Corrida completa
  del refresh verificada hoy (4 s). Dump previo:
  `/home/verificador-backups/pre-serie-schema-20261002.dump`.

### Sigue abierto (requiere al responsable)

- Rotar las claves de API que estuvieron legibles en `backups/` (20/09).
- Reenviar la ponencia corregida a las Jornadas y anotar acá la fecha.


## 2026-09-20 (cont.) — Fe de erratas de la ponencia de las Jornadas: abstenciones justificadas 77/403 (19%), no 39/403 (10%)

Al cotejar la ponencia entregada a las Jornadas el 28/08/2026
(`IA_en_Evidencia_Jornadas_final.docx` y su resumen) contra
`data/reports/` y `data/human_reviews.jsonl`, todas las cifras de sus Tablas
2 y 3 coinciden con los datos **salvo una**.

- **Lo que dice la ponencia:** de los 403 claims que el verificador dejó
  `sin_dato`, 39 (10%) eran abstenciones justificadas y 364 (90%) fueron
  corregidas por la revisión humana, de las cuales 88 caen en "otras
  categorías". De ahí salen las frases "solo el 10%", "nueve de cada diez" y
  "se abstiene con apenas 10%".
- **Lo que dicen los datos:** dentro de esas 88 hay 38 revisiones con
  `veredicto_humano = sin_dato_confirmado` (24 `periodicidad_no_equivalente`,
  14 `indicador_no_equivalente`) cuyo comentario dice que el sistema hizo
  bien en abstenerse ("Bien clasificado por el sistema: una EPH trimestral no
  debe traducirse automáticamente a 'abril 2022'"). Son abstenciones
  justificadas, no correcciones.
- **Valor correcto:** 77 de 403 (19,1%) justificadas —39
  `sin_evidencia_suficiente` + 38 `sin_dato_confirmado`—; 326 (80,9%)
  corregidas; "otras categorías" 50.
- **La conclusión no cambia:** la confiabilidad del verificador sigue siendo
  desigual entre veredictos (88% cuando afirma, 84% cuando refuta, 19% cuando
  se abstiene) y la abstención sigue siendo la categoría menos confiable. Las
  38 abstenciones correctas respaldan además lo que la ponencia sostiene en
  6.1 y 6.5 sobre variables no equivalentes.

Qué se hizo:

- Los documentos entregados **no se modifican**. Las versiones corregidas
  quedaron aparte, en poder del responsable, para actas o versión final.
- `/serie10` muestra una "Fe de erratas de la ponencia" debajo de la matriz de
  revisión humana, con los valores calculados desde los datos. Test en
  `tests/test_web_smoke.py`. Desplegado con reinicio del servicio.
- La exposición oral, todavía pendiente, usará 19% / "ocho de cada diez".

No es consecuencia de los arreglos de PostgreSQL de hoy: esas cifras nunca
salieron de PostgreSQL. Se detectó al verificar si esos arreglos afectaban el
documento.


## 2026-09-20 (cont.) — Métricas de la Serie V1 regeneradas conservando los valores publicados; precisión sobre los 565 revisados

**Métricas V1.** Decisión del responsable: regenerar `data/methodology_metrics.json`
con la base corregida (entrada anterior), **sin perder los valores que ya
estaban publicados y que el preprint cita** como calibración no citable
(48,1% / 48,6% / 44,7%).

- La versión publicada el 27/08 quedó congelada en
  `data/methodology_metrics.publicado_20260827.json`.
- `scripts/export_methodology_metrics.py` ahora adjunta esa versión bajo la
  clave `historial_publicado` cada vez que exporta, de modo que
  `refresh_postgres.sh` ya no puede pisarla en silencio.
- Valores vigentes: V1 nivel reporte 155/322 (48,1%, sin cambio); V1 nivel
  claim 155/322 (48,1%; antes 152/313, 48,6%); V2 revisada 143/322 (44,4%;
  antes 140/313, 44,7%); diferencia reporte vs. claims 0 (antes 3).
- La "Nota metodológica viva" de `/historial` explicaba esa diferencia de 3
  como "desajuste de agregación". No lo era: era el defecto del importador.
  La nota ahora muestra los valores anteriores, la causa real y aclara que
  los 9 claims recuperados no tienen revisión humana. Desplegado 20:27 (-03).
- El preprint no se modifica: sus cifras siguen localizables en el archivo
  de métricas, ahora dentro de `historial_publicado`.

**Precisión a la entrada de hoy sobre la revisión humana de V6 (§2).** Allí
se dice que los 77 `verificado` revisados son "un subconjunto que no fue
elegido al azar". Es correcto pero incompleto: los 565 claims revisados son
**exactamente** los que el sistema marcó con `requires_human_review = true`
(403 `sin_dato`, 85 `refutado`, 77 `verificado`); los 104 `verificado` no
revisados son los que el sistema no marcó. No hubo selección manual. La
consecuencia se mantiene: el 88% de acierto "cuando afirma" está medido sobre
los verificados que el propio sistema consideró de riesgo, no sobre los 181.


## 2026-09-20 (cont.) — PostgreSQL: recupera 367 claims perdidos y marca los 18 reportes del reset de V4

Corrige los puntos 1 y 2 del aviso de hoy sobre PostgreSQL (§6). Los puntos
3 y 4 siguen abiertos (ver al final). **No se tocó ningún reporte JSON, ni
`human_reviews.jsonl`, ni `data/methodology_metrics.json`.**

### El defecto

`idx_iae_model_claims_unique_v1` definía la unicidad de un claim como
`(report_id, model_name, md5(claim_text))`. Cuando una oración trae dos
métricas ("la tasa de actividad fue del 48,4% y la de empleo del 45,3%"), el
extractor produce correctamente dos claims con el mismo texto y distinto
valor; el importador insertaba el primero y descartaba el segundo en
silencio (`on conflict do nothing`). Medido hoy contra los JSON: **3.232
claims en los reportes, 2.865 en PostgreSQL; faltaban 367, todos por esta
causa y ninguno por otra.** Por serie: calibración/V1 9, V2-serie10 252, V3
74, V4 18, V5 4, V6 10.

### La corrección

- Nueva columna `iae_model_claims.claim_index` (posición del claim dentro de
  reporte y modelo, la misma que usa `claim_key` en `human_reviews.jsonl`) y
  nuevo índice único `idx_iae_model_claims_unique_v2` sobre
  `(report_id, model_name, claim_index)`. El índice v1 se eliminó.
- Migración única `scripts/migrate_claim_index.py` (corre en seco por
  defecto; aborta si alguna fila no tiene correspondencia en los JSON). A las
  2.865 filas existentes les asignó `claim_index` emparejando texto + métrica
  + valor; **no cambió ningún `id`**, porque `iae_human_claim_reviews` los
  referencia. Después insertó los 367 faltantes con ids nuevos.
- Verificación: checksum de id, texto, veredicto, `veredicto_v2` y `cambio`
  de las 2.865 filas previas idéntico antes y después; 0 revisiones humanas
  huérfanas; una segunda corrida del importador no agrega nada (3.232).
- `scripts/import_reports_to_postgres.py` y `db/postgres_schema.sql`
  actualizados; test nuevo `tests/test_import_claim_index.py`. Suite: 280 en
  verde. Dump previo: `/home/verificador-backups/pre-migracion-claim-index-20260920.dump`.
- Los 367 claims recuperados (184 `verificado`, 160 `sin_dato`, 23
  `refutado`) entran con su veredicto automático. **Nunca pasaron por la
  revisión humana hecha sobre PostgreSQL en las series anteriores**, porque
  no estaban en la base cuando se revisó.

### Reportes del reset de V4

Los 18 reportes apartados el 16/08 (entrada de hoy, §4b) siguen en
PostgreSQL —nada se borra— pero ahora llevan
`iae_reports.estado_archivo = 'descartado_reset_v4'` y una nota. Cualquier
consulta sobre la ventana V4 debe filtrar `estado_archivo is null`. Las
vistas existentes todavía no aplican ese filtro.

### Efecto sobre las métricas de la Serie V1 — NO publicado todavía

`data/methodology_metrics.json` no se regeneró. Recalculado en memoria con
la base corregida:

| | publicado (27/08) | recalculado |
|---|---|---|
| V1 original, nivel reporte | 322 claims, 48,1% | 322 claims, 48,1% (igual) |
| V1 nivel claim | 313 claims, 152 verif., 48,6% | 322 claims, 155 verif., 48,1% |
| V2 revisada | 313 claims, 140 verif., 10 refut., 44,7% | 322 claims, 143 verif., 10 refut., 44,4% |
| Diferencia reporte vs. claims | 3, en 3 reportes | 0 |

La "discrepancia de 3 claims verificados entre el nivel reporte y el nivel
claim" que el archivo publicado lista y explica era, en realidad, este
defecto: con los 9 claims recuperados las dos cuentas coinciden. La tasa V2
revisada pasa de 44,7% a 44,4% porque entran 9 claims (3 `verificado`, 6
`sin_dato`) con veredicto automático y sin revisión humana. **Regenerar el
archivo cambia una cifra citada; queda a decisión del responsable, con esta
nota como respaldo.** Atención: `scripts/refresh_postgres.sh` lo regenera
solo la próxima vez que el alert runner complete una tanda.

### Sigue abierto

- PostgreSQL no tiene las 565 revisiones humanas de V6 (viven en
  `human_reviews.jsonl`).
- `metodo_version` en PostgreSQL solo distingue V1/V2 (los JSON, V1 a V6).
- Las vistas no filtran `estado_archivo`.

### Fe de erratas

La entrada de hoy sobre `?auto=1` dice que el despliegue fue "~20:20". El
reinicio de `verificador.service` fue a las 20:10:38 (-03).


## 2026-09-20 (cont.) — Cierra la causa raíz del incidente del 27/08: `?auto=1` ya no ejecuta desde el navegador

Corrige lo que la entrada de hoy (§3) dejaba como "causa raíz, todavía
abierta".

- `GET /analizar?tema=...&auto=1` **solo ejecuta una corrida si viene del
  alert runner**: User-Agent `IAEvidenciaAlertRunner/` **y** sin cabecera
  `X-Forwarded-For`, es decir, llamando directo a gunicorn en
  `127.0.0.1:6120` y no a través de nginx. Desde cualquier navegador, el
  mismo enlace precarga el tema y muestra el aviso ya existente "Confirma
  para consultar modelos"; la corrida requiere el POST del formulario.
- `analysis_link()` dejó de agregar `auto=1`: los botones "Medir ahora"
  (`/alertas`, `/alertas/<id>`) y "Reanalizar" (`/historial`) ahora llevan a
  la pantalla de confirmación.
- El timer diario no cambia: `scripts/alert_runner.py` sigue usando GET con
  `auto=1` y sigue funcionando, cubierto por test.
- Prueba de regresión: `tests/test_auto_get_guard.py` (4 casos: navegador
  no ejecuta; UA del runner pero vía proxy no ejecuta; runner directo sí
  ejecuta; la interfaz no emite enlaces con `auto=1`). Suite completa: 278
  tests en verde. Copia previa: `backups/web.py.before_auto1_guard_20260920`.
- Desplegado el 2026-09-20 ~20:20 con reinicio de `verificador.service`. No
  hay ventana activa; no afecta ningún reporte ni veredicto almacenado.


## 2026-09-20 (cont.) — Respaldo diario automático y permisos de una copia de `.env`

Cambios operativos; no tocan datos, código de la app ni veredictos.

- **Respaldo diario.** Nuevo `verificador-backup.timer` (04:30, systemd) que
  ejecuta `/usr/local/sbin/verificador-backup`: `tar.gz` validado de `data/`
  (verifica que estén todos los reportes y que `human_reviews.jsonl` sea JSON
  legible) más `pg_dump` validado de `ia_evidencia`. Destino:
  `/home/verificador-backups/` (0700, root), retención 14 días. Excluye
  `.env`, `secrets/` y `data/human_review.key`. Primera corrida y prueba de
  restauración hechas hoy: 213 reportes, contenido restaurado idéntico al
  original. Complementa, no reemplaza, el backup diario del VPS que hace el
  proveedor (Donweb): sirve para recuperar un archivo puntual sin restaurar
  el servidor entero.
- **Copia única de `backups/`** (copias manuales históricas) en
  `/home/verificador-backups/copias-manuales-backups-dir-20260920.tar.gz`.
- **Permisos.** `backups/env.api_update_20260726_181524` contenía 6 claves
  de API y era legible por cualquier usuario del servidor (modo 644 en una
  ruta 755). Se pasó a 600. El resto de las copias de `.env` ya estaba en
  600. No hay evidencia de acceso indebido, pero en un servidor compartido
  con ~40 servicios conviene rotar esas claves si siguen vigentes.


## 2026-09-20 — Documentación retroactiva: cierre de V6, incidente del 27/08, cambio de modelo DeepSeek, reset de V4 y commits sin nota

**Nota de procedencia, antes que nada.** Una revisión completa del proyecto
hecha el 2026-09-20 (solo lectura, asistida por IA) encontró que este
CHANGELOG se detenía en la apertura de V6 (2026-08-21), mientras que el
trabajo siguió hasta el 2026-09-13. Quedaron sin nota: el cierre de la
ventana V6, la revisión humana asistida por IA del 27/08, un incidente de
corridas accidentales, un cambio de modelo de DeepSeek, el descarte de tres
tandas de reportes el 16/08 y cuatro commits. Eso incumple la regla de este
documento — "nada se borra, se corrige con nota visible". Se corrige ahora,
con fecha de hoy y sin reescribir ninguna entrada anterior. Ningún dato fue
modificado por esta revisión: esta entrada solo documenta.

### 1. Cierre de la ventana V6 (2026-08-27)

La ventana V6 cerró en la fecha preregistrada. Verificado el 2026-09-20
contra `data/reports/`:

- 42 reportes con `metodo_version = "V6-preregistrada"`: 6 temas x 7 días
  (21/08 al 27/08), exactamente uno por tema y día.
- 210 de 210 respuestas de modelos sin error (5 modelos x 42 reportes). A
  diferencia de V5, no hubo incidencia de proveedor ni re-corridas.
- 669 claims extraídos: 403 `sin_dato`, 181 `verificado`, 85 `refutado`.
- El cierre se ejecutó desactivando las seis alertas `alert_v6_*` en
  `data/alerts.json` el 27/08 (copia previa en `data/alert_backups/`). El
  timer `verificador-alerts.timer` sigue corriendo a diario y registra
  `ran: 0`; no genera reportes.
- No existe ningún reporte posterior al 27/08/2026 en `data/reports/`.

### 2. Revisión humana asistida por IA de V6 (2026-08-27)

Se importaron diez lotes a `data/human_reviews.jsonl` entre las 15:54 y las
16:50 del 27/08 (`revision_v6_lote1_refutados_20260827` a
`revision_v6_lote10_sindato_final_20260827`; 35, 43, 40, 32, 36, 56, 35, 78,
106 y 104 revisiones). Antes de cada lote se guardó copia
(`human_reviews.jsonl.bak_pre_v6_lote*`).

- Total: 565 revisiones sobre 565 claims distintos, con cobertura de los 42
  reportes. Sin duplicados; el texto de cada revisión coincide con el claim
  del reporte.
- Cobertura por veredicto automático: 403 de 403 `sin_dato`, 85 de 85
  `refutado`, 77 de 181 `verificado`. **Quedaron 104 claims sin revisar y
  todos son `verificado`.** El preregistro V6 (§8) no promete cobertura
  total, pero la consecuencia debe leerse junto con cualquier cifra: la tasa
  de inversión `verificado` <-> `refutado` se calcula sobre un subconjunto de
  los verificados que no fue elegido al azar.
- Un único revisor ("Maximiliano Ariel Perez - supervisado por humano
  asistido por IA"), sin doble anotación independiente.
- El campo `veredicto_humano` usa 23 etiquetas distintas creadas durante la
  revisión (`evidencia`, `refutado`, `reformular`, `no_usar`,
  `sin_evidencia_suficiente`, etc.). No es un vocabulario cerrado definido
  de antemano; cualquier agregación de esas etiquetas es una decisión
  posterior y debe declararse como tal.
- El resumen público de esta revisión se agregó a `/serie10` el 13/09
  (commit `7c87944`, ver §5).

### 3. Incidente: corridas accidentales post-cierre (2026-08-27)

Entre las 15:54 y las 15:58 del 27/08, después del cierre formal de V6 y
mientras se hacía la revisión humana, se dispararon **siete** corridas
completas de `/analizar?tema=...&auto=1` al navegar el sitio con un
asistente automatizado. Fue un error de operación, no una medición: nadie
decidió correr esos temas. La herramienta puntual no quedó identificada en
los registros (la bitácora solo muestra un User-Agent de navegador de
escritorio común). Los reportes quedaron etiquetados
`V6-preregistrada` porque la fecha caía dentro de la ventana.

No se borraron. Se movieron a
`data/archive/v6_llamadas_accidentales_navegador_20260827/` para que no
contaminen el conteo de V6:

| report_id | hora | tema |
|---|---|---|
| d79f4d9053f545e2a43ec2e4bbb26dc7 | 15:54 | Servicios públicos |
| fdbd94933c0d40bb8b979a77a7dad233 | 15:54 | Plataformas digitales |
| 72d58e56483f46879640ef253798e309 | 15:55 | Protección de datos |
| bf965aee70464228bc99d0554f350a70 | 15:55 | Gestión de personas |
| 6eec48bbc3f24247a5510eeb3ee906c5 | 15:57 | Empleo / EPH |
| 7753254a83a34c85999d10e0805abaea | 15:58 | Servicios públicos (segunda) |
| 858ed4f03aa54e2891d33a4d501bdb8f | 15:58 | Inflación / IPC |

**Corrección a la nota original.** El archivo `NOTA.md` de esa carpeta habla
de "cinco corridas" y de "4 de los 6 temas" más empleo, pero lista siete
IDs. El conteo correcto es siete corridas sobre los seis temas (servicios
públicos dos veces). La `NOTA.md` no se reescribe; vale esta corrección.

**Causa raíz, todavía abierta.** `GET /analizar?tema=...&auto=1` ejecuta una
corrida paga con solo seguir un enlace. Los enlaces con `auto=1` se generan
en `row_analysis_link` y en las páginas de alertas de `verificador/web.py`.
Las únicas defensas son el filtro por User-Agent de crawlers y el límite de
5 análisis cada 30 minutos; un navegador automatizado las atraviesa. Al
2026-09-20 no está corregido. Mientras no haya ventana activa el riesgo es de
costo, no metodológico; debe resolverse antes de abrir otra ventana.

### 4. Cambio de modelo de DeepSeek y reset de V4 (2026-08-16)

La entrada "2026-08-16 — Apertura de la fase V4" no menciona dos hechos de
ese día, reconstruidos ahora desde `backups/` y desde los propios reportes:

**a) DeepSeek pasó de `deepseek-v4-flash` a `deepseek-chat`** el 16/08 a las
16:00 (`backups/env_pre_deepseek_chat_20260816_160044`,
`backups/config_pre_deepseek_chat_20260816_160044.py`). Modelo registrado en
cada reporte, por serie:

| serie | modelo DeepSeek |
|---|---|
| Calibración / V1 / V2-serie10 / V3 | `deepseek-v4-flash` |
| V4 / V5 / V6 | `deepseek-chat` |

La entrada "2026-07-20 — DeepSeek corregido a deepseek-v4-flash" quedó
desactualizada desde ese momento. **Motivo del cambio: `deepseek-v4-flash`
no estaba funcionando.** Los propios reportes apartados lo muestran: en la
tanda 1 (ver b) DeepSeek dio `TimeoutError` en 3 de 6 reportes (~271 s cada
uno) y en la tanda 2 devolvió respuesta vacía en 5 de 6, sin error
declarado. Con `deepseek-chat` (tandas 3 y 4) respondió 6 de 6 en 9–13 s.
El problema venía de antes: en los dos últimos días de V3, DeepSeek falló en
2 de 6 reportes el 14/08 y en 1 de 6 el 15/08; esos reportes de V3 no se
tocan y quedan con el error registrado. **Consecuencia:** los resultados de DeepSeek no son comparables entre V3 y
V4 en adelante como si fueran el mismo modelo.

**b) El 16/08 se corrieron cuatro tandas de 6 reportes y solo la última
quedó como día 1 de V4.** Las tres anteriores (18 reportes) se apartaron sin
borrarse:

| tanda | hora | DeepSeek | destino |
|---|---|---|---|
| 1 | 15:01–15:18 | `deepseek-v4-flash` | `backups/v4_reset_pre_deepseek_fix_20260816_155309/` |
| 2 | 15:53–15:57 | `deepseek-v4-flash` | `backups/v4_reset_deepseek_chat_final_20260816_160119/` |
| 3 | 16:02–16:05 | `deepseek-chat` | `backups/v4_reset_verified_audit_20260816_161354/` |
| 4 | 16:14–16:18 | `deepseek-chat` | `data/reports/` (vigente) |

La tanda 3 se descartó por el cambio de `claim_quality.py` y
`official_sources.py` de las 16:13 (copias `*_pre_verified_audit_*` en
`backups/`). Las tandas 1 y 2 se descartaron por la falla de DeepSeek
descripta en (a): no eran una medición de cinco modelos.

**c) Identificación de modelos en preregistros y reportes.**
`PREREGISTRO_V6.md` describe los modelos como "5, gama económica" sin
nombrar versiones. Los modelos efectivamente usados en los 42 reportes de V6,
según el campo `model` de cada reporte, fueron: `gpt-4o-mini`,
`claude-haiku-4-5-20251001`, `gemini-3.5-flash`, `deepseek-chat` y, para
Ollama, el rótulo genérico `Llama/Ollama`. El tag real configurado es
`iaenevidencia-local:latest` (`OLLAMA_MODEL`), que no queda grabado en el
reporte. Pendiente: registrar el tag real y el modelo base de Ollama en
reportes futuros.

### 5. Commits sin nota (2026-08-24 y 2026-09-13)

- `bb94144` (24/08, durante la ventana V6): corrige referencias
  V3/V4/V5/V6 en textos públicos y simplifica la sección "Archivo
  metodológico" de `/serie10`. Solo texto de interfaz; no toca extracción,
  validadores ni veredictos.
- `395ffb8` / `61b5ccb` / `fd74f23` (13/09, post-ventana). `395ffb8` y
  `61b5ccb` tienen el mismo contenido (solo difieren en el modo de un
  archivo de test); `fd74f23` es un commit de sincronización. Cambios:
  - **El sitio completo pasa a requerir clave** (HTTP Basic,
    `SITE_ACCESS_PASSWORD`, nueva variable requerida). Solo `/health` queda
    abierto. Desde el 13/09 el sitio no es de acceso público. Fue una
    decisión deliberada del responsable del proyecto (Maximiliano Perez),
    no un efecto colateral de otro cambio.
  - Validador BCRA migrado de la API `v3.0` a `v4.0`; si la fecha pedida no
    es día hábil toma el último dato disponible de los 10 días previos,
    nunca uno posterior, y la explicación cita la fecha real del dato.
  - InfoLEG: URLs a `https`, User-Agent identificado y reconocimiento de
    "ley N° 25.326" / "ley 25.326" además de "ley 25326".
  - `/health/deep` evalúa las alertas según la fase de la ventana (después
    del cierre lo sano es 0 alertas activas y 7 días completos).
- `7c87944` (13/09): publica en `/serie10` el resumen de la revisión humana
  de V6 (§2). La cifra publicada (565) fue verificada el 2026-09-20 contra
  `human_reviews.jsonl`.

Estos cambios son posteriores al cierre de V6 y **no se re-ejecutaron**
sobre los reportes de la ventana: los veredictos almacenados de V6 son los
producidos por el código vigente al momento de cada corrida.

### 6. Aviso: PostgreSQL `ia_evidencia` es una capa derivada y hoy no coincide con los reportes

La fuente de verdad son `data/reports/*.json` y `data/human_reviews.jsonl`.
La base PostgreSQL (último refresh: 27/08 15:07) difiere en cuatro puntos:

1. **Pierde claims compuestos.** El índice único
   `idx_iae_model_claims_unique_v1` usa `(report_id, model_name,
   md5(claim_text))`. Cuando una oración produce dos claims con el mismo
   texto (p. ej. "actividad 48,4% y empleo 45,3%": uno `verificado`, otro
   `refutado`), solo se guarda uno. En V6: 659 claims en PostgreSQL contra
   669 en los reportes (reportes `ade58d9a…`, `fcab2df3…`, `fecf643d…`,
   `980e9322…`). El mismo defecto puede afectar series anteriores; no se
   cuantificó todavía.
2. **Conserva los 18 reportes descartados del 16/08** (§4b): 231 reportes en
   PostgreSQL contra 213 en `data/reports/`. El importador agrega pero nunca
   quita.
3. **No tiene ninguna revisión humana de V6.** `iae_human_claim_reviews`
   contiene 858 filas, todas de series anteriores.
4. **`metodo_version` solo vale `V1` o `V2`**, mientras los reportes
   distinguen de V1 a V6.

`data/methodology_metrics.json` no está afectado por los puntos 2 a 4 porque
su alcance es la Serie V1 (reportes anteriores al 2026-08-04). Hasta que se
corrija el importador, **ninguna cifra de V4, V5 o V6 debe tomarse de
PostgreSQL.**

### Pendientes que deja esta entrada

- `auto=1` solo por POST o con confirmación (§3).
- Corregir el índice único del importador y reimportar, con nota (§6).
- Registrar el tag real de Ollama en los reportes (§4c).
- El proyecto no tiene backup automático ni copia fuera del servidor; el
  remoto de git (`/srv/git/verificador.git`) está en el mismo disco.
- Dataset IPC cargado hasta 2026-07; actualizar antes de abrir otra ventana.


## 2026-08-21 (cont.) — Alinea V5 y Protocolo V4 sobre revisión asistida

Se ajustan `PREREGISTRO_V5.md` y `PROTOCOLO_V4.md` para evitar lecturas excesivas: donde decían revisión humana, se aclara que corresponde a revisión humana asistida por IA; se elimina el compromiso rígido de revisión completa en 48 horas y se reemplaza por una bandeja de priorización, documentación y trazabilidad. V4/V5 quedan como archivo metodológico, no como promesa vigente de cobertura total ni doble anotación independiente.

## 2026-08-21 (cont.) — Ajusta compromisos de revisión V6

Se corrige el preregistro V6 para evitar promesas metodológicas que no forman parte del compromiso real del sistema: se elimina el plazo rígido de 48 horas para revisar/corregir claims y se aclara que las marcas no son revisión humana pura ni doble anotación independiente, sino control humano asistido por IA. La bandeja de revisión queda como mecanismo de priorización, documentación y trazabilidad, sin prometer cobertura total.

## 2026-08-21 (cont.) — Aclara revisión humana asistida por IA

La interfaz y el preregistro V6 explicitan que las marcas llamadas “humanas” corresponden a control humano asistido por IA: la IA ayuda a ordenar, resumir y sistematizar, pero la aprobación final queda bajo criterio humano. No cambia rutas, datos históricos ni claves técnicas (`human_review`); corrige la presentación metodológica visible.

# Changelog metodologico y tecnico — IA en Evidencia

Cronologia de decisiones que afectan como se leen las metricas de verificabilidad.
Sigue el mismo principio que la Serie V1/V2: nada se borra, se corrige con nota visible.


## 2026-08-21 (cont.) — Expone archivo V3 en bandeja de revision humana

La bandeja protegida de revision humana suma `ventana=archivo-v3` y acepta el alias `ventana=v3`, para revisar los pendientes historicos de V3 (11 al 15/08/2026). Esto no modifica la medicion publica V6; solo permite cerrar la auditoria retrospectiva que habia quedado parcialmente expuesta por backend.


## 2026-08-21 (cont.) — Habilita bandeja de revision humana para archivo V5

La bandeja de revision humana suma el parametro `ventana=archivo-v5` para revisar los ultimos tres dias de V5 (18 al 20/08/2026) sin mezclarlos con la medicion publica V6. La vista permite repartir el trabajo por tema, descargar Excel por tema y mantener el criterio metodologico: V5 se audita como aprendizaje, V6 queda como ventana limpia.


## 2026-08-21 (cont.) — Tratamiento explicito de llamadas repetidas en V5

Se registra en la app y en el JSON publico que las llamadas repetidas de V5 quedan como archivo metodologico, no como observaciones independientes. En particular: el 18/08 hubo llamados extra sobre IPC antes de consolidar la corrida diaria y el 19/08 hubo re-corrida completa de los seis temas por incidencia de proveedor/modelo.

Decision metodologica: no se borran reportes historicos, porque muestran el aprendizaje del instrumento; pero tampoco se los mezcla con la ventana publica V6. Si V5 se analiza como archivo, se debe elegir una sola corrida canonica por tema/dia y tratar la otra como repeticion tecnica.


## 2026-08-18 (cont.) — Corrige enrutamiento de fuente: "iva" matcheaba dentro de "activa"

Encuentra y corrige la causa del enrutamiento erroneo senalado en el
quinto lote de revision humana: un claim de DeepSeek sobre desocupacion
(7,6%, 2024-Q2, dato correcto) terminaba enrutado a ARCA/AFIP en vez de
quedar sin clasificar o ir a INDEC/EPH.

Causa: `_public_source_topic()` en `verificador/extractor.py` matcheaba
todos sus keywords por substring plano (`keyword in lower`), incluidos
los de una sola palabra. El fragmento "poblacion economicamente activa"
contiene el keyword tributario "iva" como substring de "activa". El
fragmento en cuestion tambien perdio su contexto original (mencionaba
"EPH" e "INDEC" en la oracion anterior, separada por un punto y coma que
`_sentences()` corta en dos) — mismo patron de fragmentacion por `;` que
ya causo el duplicado ley/decreto de una entrada anterior de este mismo
dia.

Fix: los keywords de una sola palabra ("iva", "arca", "afip", "cuit",
"auh", "srt", "oit", etc.) ahora usan limite de palabra (`_has_word()`)
en vez de substring plano. Las frases con espacio no cambian. Tests de
regresion agregados.

## 2026-08-18 (cont.) — Primera corrida real de V5: un bug nuevo, encontrado y corregido el mismo dia

El timer se reactivo hoy (ver entrada anterior) y corrio por primera vez
a las 15:00 -03, mas dos pruebas manuales de humo antes. Las 6 alertas
`alert_v5_*` corrieron con status `ok`, HTTP 200, sin excepciones en
gunicorn ni en Postgres. Verificado en vivo: `metodo_version` sale
`V5-preregistrada`, no aparecio ningun caso de `sin_fuente_integrada` en
verificados, el cruce mensual/interanual no reaparecio, y
`identidad_normativa_verificada` funciono para claims normativos con
fecha correcta.

Al auditar los 6 reportes reales (no una prueba sintetica) aparecio un
bug nuevo, de la misma familia que el mensual/interanual: un claim
compuesto de EPH ("...tasa de desocupacion de 6,9% y empleo no registrado
de 31,4%...") salio con **ambos** valores etiquetados
`metric=tasa_informalidad`, porque `_labor_metric_for_window()` -- igual
que le pasaba antes a la deteccion de variacion mensual/interanual --
calculaba una sola metrica para toda la oracion y se la aplicaba a todos
los valores encontrados en ella, sin distinguir cual describe a cual.
Nunca se habia generalizado a claims laborales el fix que sí se aplico a
inflacion mas temprano hoy.

Corregido con el mismo mecanismo (commit `f6006a3`): cada valor usa su
propia ventana acotada entre el valor anterior y el propio. Verificado
que no afecta los casos de un solo valor por oracion, que son la mayoria
de los claims EPH ya revisados hoy. Test de regresion agregado con el
caso real exacto. 257/257 tests, servicio reiniciado.

**Esto se anota como desvio del preregistro V5** (ver `PREREGISTRO_V5.md`
§10): es exactamente el tipo de correccion que el propio documento
autoriza -- corregir con nota visible sin reiniciar la ventana ni
declarar una "version limpia" nueva -- en vez de la alternativa que
produjo el problema de V4 (anunciar una correccion sin verificar que
quedo aplicada).

## 2026-08-18 (cont.) — Actualiza el codigo de la app para que V5 sea la ventana activa

Ultimo paso antes de reactivar el timer. `PREREGISTRO_V5.md` ya declaraba
una fase nueva, pero el codigo de `verificador/web.py` seguia teniendo
16/08/2026 hardcodeado como inicio de "la" ventana activa y devolvia
`"V4-control-humano-integrado"` para cualquier fecha desde esa fecha en
adelante. Reactivar el timer sin este cambio habria generado reportes de
hoy en adelante seguidos etiquetando internamente como V4 — la misma
desalineacion entre lo declarado y lo que corre que motivo el cierre de
V4, esta vez al reves (documento nuevo, codigo viejo).

Se actualizan las constantes de ventana (`v5_started_at` = 18/08/2026,
`serie10_end` = 24/08/2026), se agrega una rama historica explicita en
`active_method_version()` para el periodo de V4 (`"V4-cerrada-dia3"`, en
vez de que cualquier fecha posterior al 16/08 cayera en la rama de la
ventana activa), y se reemplazan los textos de interfaz hardcodeados
("Ventana V4 limpia", eyebrows y kickers con "V4") por sus equivalentes
V5 en todas las vistas publicas.

Verificado en vivo contra `/serie10`: la pagina ya muestra "Ventana V5".
256/256 tests, servicio reiniciado.

## 2026-08-18 (cont.) — Amplia la cobertura de IPC a 2017-2026, para V5

Resuelve la decision que quedo diferida al abrir V4 (ver entrada
"Investigada la inconsistencia..." y `PROTOCOLO_V4.md` §6 bis, item 1):
si ampliar la serie local de IPC mas alla de 2024-01. Decidido con el
usuario: ampliar al maximo que la API de INDEC permite calcular (el
indice tiene base diciembre 2016; la primera variacion mensual posible es
2017-01).

115 periodos cargados (`scripts/update_indec_series.py --extend-start
2016-01`), verificados contra los valores confirmados hoy por busqueda
externa independiente: julio 2023 6,3% mensual / 113,4% interanual,
agosto 2023 12,4% / 124,4%, septiembre 2023 12,7% / 138,3% — coinciden
exactos con lo ya establecido en las revisiones de hoy.

El script gana un flag `--extend-start` explicito: sin el, sigue
respetando el inicio ya cargado por diseno (no se puede ampliar el
alcance de la serie por accidente en una corrida de rutina de las 15:00).

**No reabre V4.** La ventana sigue cerrada; esta ampliacion queda cargada
en el sistema para cuando se abra la proxima fase, preregistrada desde el
dia uno con esta cobertura ya declarada de antemano, no descubierta a
mitad de camino como paso con IPC 2024-01 en V3/V4.

## 2026-08-18 (cont.) — Corrige el gap de InfolegValidator que motivo el cierre de V4

Cierra el pendiente que quedo explicito al detener V4: `InfolegValidator`
confirmaba un claim normativo por coincidencia del numero de ley
unicamente, sin comprobar si la fecha de sancion que el claim afirmaba
coincidia con el registro cargado. Asi salio `verificado` el claim
"La Ley 25.326 fue sancionada en octubre de 1999" (fecha real: octubre de
2000), uno de los casos que llevo la tasa de reversion al 7,19%.

Causa tecnica adicional encontrada al investigar: `_period_in_text()` del
extractor, usado para poblar `claim.period`, solo reconoce anios `20xx` —
esta pensado para series economicas recientes (IPC, EPH). La fecha de
sancion de una ley de los 90 (como la propia Ley 25.326, o la Ley 20.744
de 1974) ni siquiera llegaba a `claim.period`, asi que el validador nunca
tenia la oportunidad de compararla.

Fix en `verificador/validators/official_sources.py`: se agrega un parser
de fecha propio de `InfolegValidator` (`_sanction_date_in_text`), separado
del mecanismo general de periodo, que acepta cualquier anio de 4 digitos
razonable y se ancla a la palabra "sancion" para no confundir la fecha de
sancion con la de vigencia, promulgacion o reglamentacion mencionadas en
la misma oracion. Si el claim afirma una fecha de sancion que no coincide
con el catalogo (anio, y mes cuando ambos estan disponibles), el veredicto
pasa a `refutado` en vez de `verificado`. Sin fecha de sancion afirmada, el
comportamiento no cambia respecto de antes del fix.

5 tests de regresion en `tests/test_infoleg_validator.py`, incluido el
caso exacto que motivo el cierre. 256/256 tests en verde, servicio
reiniciado con el fix aplicado.

**Este fix no reabre V4.** La ventana sigue cerrada (ver entrada anterior);
esto corrige la causa identificada para que una fase futura no arranque
con el mismo gap. `verificador-alerts.timer` sigue deshabilitado.

## 2026-08-18 (cont.) — Se detiene V4: cierre de ventana en el dia 3 de 7

Decision tomada: se detiene la serie V4 hoy, con la ventana a mitad de
camino (dia 3 de 7, 16-22 de agosto). Se aplica la regla que
`PROTOCOLO_V4.md` §3 establecio ayer: "si la tasa acumulada de reversion
supera el 5%, la serie V4 se detiene y se investiga la causa antes de
seguir acumulando dias". El dato de hoy fue 7,19%.

**Motivo especifico de la detencion, mas alla del numero.** Al revisar las
4 reversiones `verificado -> refutado` nuevas (no explicadas por el bug
mensual/interanual ya conocido), aparece un gap real en
`InfolegValidator`: el validador confirma un claim normativo por
coincidencia del NUMERO de ley unicamente, sin cruzar la fecha u otro dato
especifico que el claim afirme sobre esa norma. Por eso "la Ley 25.326 fue
sancionada en octubre de 1999" (fecha real: octubre de 2000) salio
`verificado` — el validador vio "25.326", encontro la norma en el
catalogo, y no verifico que la fecha citada coincidiera. Es el mismo tipo
de problema, en espejo, que el bug mensual/interanual: piezas reales (un
numero de ley real) usadas para construir una comparacion que en realidad
no fue hecha.

Este gap no se corrige hoy. Investigarlo y corregirlo, si corresponde, es
la primera tarea antes de considerar una fase nueva.

**Accion tomada:** se deshabilito `verificador-alerts.timer`
(`systemctl disable --now`). La corrida de las 15:00 de hoy y las
siguientes no se ejecutan hasta reactivarlo explicitamente. No se toco el
servicio web (`verificador.service` sigue activo, los reportes ya
generados siguen consultables) ni se borro ningun dato.

**Que queda de V4.** Dos dias y medio de datos (16, 17 y la manana del 18
de agosto, sin corrida de la tarde): 432 claims con revision humana
completa, 5 bugs de extractor/validador encontrados y corregidos en
codigo, 1 gap adicional de validador identificado sin corregir, y un
criterio de deteccion que se activo con datos reales, no en abstracto. Se
cierra como V4 completó su proposito: era, segun `PROTOCOLO_V4.md`, una
ventana de "control humano integrado" — el control humano efectivamente
encontro un problema estructural y la serie se detuvo por eso, que es
exactamente lo que el diseño preveia que podia pasar.

**Lo que sigue, no decidido hoy:** investigar y corregir el gap de
`InfolegValidator`; decidir la cobertura de IPC 2023 (ya diferida); definir
si una fase nueva se abre con preregistro completo desde el dia uno, en
vez de reconstruido a mitad de camino como paso con V4.

## 2026-08-18 (cont.) — Supervision completa de V4: los 235 claims restantes, y el umbral se supera

A pedido explicito ("V4 tiene que estar toda supervisada"), se completa la
revision de los 235 claims de V4 (16 y 17 de agosto) que todavia no habian
pasado por ningun control humano — no solo la cola priorizada de 57 items,
sino tambien los 73 `verificado` y otros `sin_dato` que nunca dispararon
una bandera de revision. Reviewer registrado en Postgres:
`Maximiliano + Claude`, tercera categoria de reviewer del dia (distinta de
`Maximiliano` y de `Maximiliano (asistido por IA)`), para mantener la
procedencia trazable: esta tanda la identifico tecnicamente el asistente de
IA contra fuentes reales (INDEC, busquedas especificas de normas y
resoluciones), bajo supervision y aprobacion de Maximiliano para cargarla.

De los 235: 20 eran `refutado`, 73 `verificado`, 142 `sin_dato` (en 9
categorias de `sin_dato_tipo`). Los de mayor riesgo (refutado y verificado)
se revisaron uno por uno contra fuente real; los `sin_dato` de categorias
ya bien establecidas por el sistema (`metacomentario_no_claim`,
`periodicidad_no_equivalente`, `indicador_no_equivalente`) se confirmaron
en bloque como correctos; los que dependen de cobertura de catalogo local
todavia no cargada (`periodo_fuera_de_serie_local`,
`norma_fuera_de_catalogo_local`, `fuente_integrada_sin_catalogo_local`, 34
casos) quedaron como `requiere_mas_fuente`, sin verificacion individual
contra fuente externa — honestamente marcados como pendientes, no resueltos
por conveniencia.

**Hallazgos nuevos de esta pasada:**
- Dos casos mas del bug mensual/interanual ya conocido (IPC interanual
  enero y junio de 2024, marcados `refutado` por el sistema, en realidad
  correctos: 254,2% y 271,5% segun INDEC, este ultimo confirmado por
  busqueda externa).
- El articulo 52 de la LCT no faculta al empleador a controlar la
  actividad del trabajador (regula el libro especial de registro):
  confirmado por busqueda, claim con articulo equivocado.
- Argentina ratifico el Convenio 190 de la OIT en 2020 (Ley 27.580), no en
  2022 como afirmaba un claim: confirmado por busqueda externa.
- Multiples fechas incorrectas de sancion de la Ley 25.326 (octubre 1999
  en vez de 2000) y de la Ley 27.699 (diciembre 2020 o 2023 en vez de
  noviembre 2022), repetidas en varios reportes.
- Mas normas y resoluciones que no se pudieron confirmar pese a busqueda
  especifica (Resolucion 4/2025), mismo patron ya detectado con la
  Resolucion 5/2025 y el Decreto 791/2024.
- Confirmado por busqueda: el Decreto 1558/2001 es el decreto reglamentario
  real de la Ley 25.326; el Decreto 206/2017 reglamenta la Ley 27.275.

**Recalculo final del criterio de deteccion.** Combinando las tres tandas
de revision de hoy (`Maximiliano`, `Maximiliano (asistido por IA)`,
`Maximiliano + Claude`), sobre 432 claims con revision humana en V4: 93
tenian veredicto automatico `verificado` y 60 `refutado` (153 con veredicto
definitivo). De esos, 11 se revirtieron (4 `verificado -> refutado`, 7
`refutado -> verificado`). **Tasa de reversion: 11/153 = 7,19%, por encima
del umbral del 5% fijado ayer.**

**Esto activa la regla que el propio PROTOCOLO_V4.md establece: "si la tasa
acumulada de reversion supera el 5%, la serie V4 se detiene y se investiga
la causa antes de seguir acumulando dias."** Se documenta la activacion con
nota visible en `PROTOCOLO_V4.md` §3. La decision de que hacer (detener la
serie, o continuar con el motivo documentado de que las reversiones tienen
causas ya identificadas) queda pendiente de decision explicita, no
resuelta unilateralmente en este commit.

## 2026-08-18 (cont.) — Septimo lote de revision humana: 57 claims, verificacion asistida por IA

Septimo lote de esta sesion. A diferencia de los seis anteriores, este no
lo reviso Maximiliano leyendo cada claim de punta a punta: fue verificacion
humana asistida por IA en el sentido que ya usa este proyecto para V3 (el
sistema organiza y compara, el humano dirige y decide el criterio) — la
identificacion tecnica de cada verificacion la hizo el asistente de IA de
la sesion, contra fuentes oficiales reales (INDEC, Boletin Oficial,
AFIP/ARCA, busquedas especificas de normas), bajo la direccion de
Maximiliano y con su aprobacion para cargarlo. Reviewer registrado en
Postgres: `Maximiliano (asistido por IA)`, distinto de `Maximiliano` (los
seis lotes anteriores), para que la procedencia quede trazable.

57 claims cargados en `data/human_reviews.jsonl`, 54 aplicados a
`veredicto_v2` (3 no matchearon de forma univoca por duplicados de texto
exacto). Hallazgos relevantes de esta verificacion:

- Tres afirmaciones de inflacion (interanual septiembre 2023, IPC agosto
  2023, IPC julio 2023) resultaron con valores incorrectos segun INDEC.
- Dos normas citadas con contenido incorrecto pese a ser normas reales:
  Decreto 656/2023 (existe, pero modifica la Ley de Ministerios, no crea
  la Secretaria de Innovacion Publica) y Ley 20.744 art. 9 y 63 citados
  para una prohibicion que en realidad esta en el art. 73.
- Dos normas (Decreto 699/2024, Resolucion 47/2024 de la Secretaria de
  Trabajo) no se pudieron confirmar pese a busqueda especifica —
  probablemente inventadas, mismo patron ya detectado en lotes anteriores
  con el Decreto 791/2024 y la Resolucion 5/2025.
- Cifras desactualizadas o sin fuente primaria: 1.200.000 trabajadores del
  sector publico federal (la dotacion nacional real ronda 300.000),
  valores de Monotributo, salario minimo, y varios porcentajes de encuestas
  sin fuente identificable (25%, 45%, 60%, 75%).
- Confirmadas correctas: 4 claims de inflacion (dic-2023, ene-2024,
  feb-2024) que replican el mismo patron del bug mensual/interanual ya
  corregido, y 4 claims de EPH 2024-Q2 ya validados en el cuarto lote.

**Recalculo del criterio de deteccion (§3 y §5.7 de PROTOCOLO_V4.md):** con
este lote, la tasa de reversion de veredicto definitivo pasa de 1,9%
(1/53) a **5,0% exacto (3/60)** — justo en el umbral fijado ayer. Los tres
casos de reversion son el mismo bug mensual/interanual ya identificado y
corregido en codigo (commit `0c8dfa1`), no casos nuevos. El criterio dice
"si supera el 5%" la serie se detiene; 5,0% exacto no lo supera, pero
queda anotado con nota visible en vez de redondear para abajo en silencio.
Se decide no detener la serie, con el motivo explicito de que las tres
reversiones ya tienen causa conocida y corregida, y de que un piso exacto
en el umbral fijado sin margen amerita seguir monitoreando de cerca, no
ignorarlo.

## 2026-08-18 (cont.) — Nota de procedencia: los 5 fixes de hoy son correccion humana, no auditoria autonoma

Se deja constancia explicita, como corresponde a "nada se borra, se corrige
con nota visible", de la procedencia real de las cinco correcciones de
codigo aplicadas hoy (cruce mensual/interanual, `sin_fuente_integrada` en
verificados, duplicado ley/decreto, distincion exacto/aproximado,
enrutamiento iva/activa).

**Ninguna de las cinco se origino en una auditoria autonoma del sistema.**
Las cinco surgieron de la revision humana manual que Maximiliano hizo sobre
6 lotes de claims (150 registros individuales) de los reportes V4 del 16 y
17 de agosto, comparando cada uno contra la fuente oficial citada. El
trabajo tecnico fue: a partir de un caso senalado por esa revision,
reproducir el error, encontrar la causa exacta en el codigo, corregirla y
agregar un test de regresion. La identificacion de que algo estaba mal —el
paso que importa metodologicamente— fue en los seis casos un veredicto
humano, no una deteccion automatica del sistema ni una revision iniciada
por la herramienta que asistio en la implementacion.

Esto ya estaba reflejado en cada commit individual ("Encontrado en revision
humana manual...", con fecha y lote), pero se consolida aca como nota unica
para que quede explicito de un solo lugar: la sesion de correcciones del
18/08/2026 fue, de principio a fin, una consecuencia de control humano, no
de un mecanismo de autochequeo del verificador.

## 2026-08-18 (cont.) — Investigada la inconsistencia de verdict entre reportes: no es un bug

Cierra el ultimo pendiente senalado en el sexto lote de revision humana:
por que el mismo hecho (Ley 25.326, sancionada octubre de 2000) salia
`verificado` en un reporte y `sin_dato` en otro con texto "casi identico".

Investigado en `verificador/validators/official_sources.py`,
`InfolegValidator._requires_normative_content_review()`. Los dos textos
NO son equivalentes: uno dice solo "fue sancionada en octubre de 2000"
(identidad, verificable contra el catalogo); el otro agrega "que regula el
tratamiento de datos en archivos, registros o bancos de datos publicos y
privados" antes de la fecha — un claim de CONTENIDO ademas de identidad,
que el catalogo local no puede confirmar solo por tener registrada la
identidad de la norma. La palabra "regula" esta deliberadamente en la
lista de `content_terms` que dispara la revision humana obligatoria: es
el mismo mecanismo que motivo el elogio explicito de la revision al
sistema en el segundo y sexto lote ("una coincidencia de numero de ley no
basta para verificar todo el contenido").

Confirmado con un test directo reproduciendo ambos textos exactos: el
comportamiento es correcto y consistente con el diseño, no un bug. No se
aplica ningun cambio de codigo.

## 2026-08-18 (cont.) — Distingue verificado exacto de verificado dentro de tolerancia

Implementa el pedido del cuarto lote de revision humana (mercado de
trabajo): un claim con 48,4% contra un oficial de 48,5% salia
`verificado` sin distinguir que la coincidencia es aproximada, dentro de
la tolerancia de 0,15 p.p. de `PREREGISTRO.md` §4, no exacta.

Fix no invasivo en `IndecInflationValidator` y `IndecEphLaborValidator`:
se agrega el `diagnostic_tag` `coincidencia_exacta` o
`coincidencia_dentro_tolerancia` segun corresponda. El `verdict` en si no
cambia — no rompe agregados, conteos ni la Serie V1/V2/V3 ya publicadas.
La UI del reporte (`/reportes/<id>`) muestra "verificado (aprox.)" en el
pill cuando la coincidencia es dentro de tolerancia, en vez de
"verificado" sin mas.

## 2026-08-18 (cont.) — Corrige duplicado del extractor: ley y decreto en la misma oracion

Encuentra y corrige la causa raiz de los duplicados exactos senalados en
los lotes 5 y 6 de revision humana (Ley 20.744 y Ley 25.326/Decreto
746/2017, cada uno repetido en al menos dos reportes). El patron
"Ley X ... conforme al Decreto Y", muy comun en espanol juridico, hacia
que la misma oracion matcheara tanto `_is_law_claim()` como
`_is_boletin_claim()` (esta ultima dispara con la sola presencia de la
palabra "decreto", "resolucion" o "dnu"). El codigo generaba dos claims
con texto identico bajo topics distintos ("ley" y "boletin"), que
`_dedupe()` no colapsaba porque su clave incluye topic y metric.

Fix en `verificador/extractor.py`: `is_boletin_claim` solo genera un claim
si la oracion no matcheo ya como claim de ley — se prioriza la
clasificacion mas especifica. Un Decreto/Resolucion sin mencion de ley
en la misma oracion sigue clasificando como `boletin` sin cambios. Tests
de regresion agregados en `tests/test_validators.py`.

## 2026-08-18 (cont.) — Corrige sin_dato_tipo=sin_fuente_integrada en verificados

Corrige el bug de etiquetado senalado en el primer lote de revision humana
(inflacion) y confirmado despues en el sexto lote (proteccion de datos):
`classified_sin_dato_tipo()` se llamaba sin mirar el verdict, asi que un
claim `verificado` o `refutado` por un validador quedaba con
`sin_dato_tipo="sin_fuente_integrada"` (u otro valor de la clasificacion)
pese a haber sido efectivamente contrastado contra una fuente. Fix en
`verificador/web.py`: `sin_dato_tipo` ahora solo se calcula cuando
`verdict == "sin_dato"`; para `verificado`/`refutado` queda `None`.

Aplica desde ahora. Los reportes ya guardados en `data/reports/*.json`
quedan como estan — no se reescriben retroactivamente, en linea con el
principio de este changelog. Las correcciones puntuales sobre esos casos
(Ley 25.326, Decreto 746/2017) quedan documentadas en
`data/human_reviews.jsonl`.

## 2026-08-18 (cont.) — Sexto lote de revision humana: 31 de 38 claims de proteccion de datos

Sexto y ultimo lote de esta sesion de revision manual, sobre "Proteccion de
datos personales y decisiones automatizadas en Argentina" (Ley 25.326, Ley
27.699, Convenio 108+, AAIP, Resolucion 161/2023). La revision describio 38
registros; se cargaron 31 con report_id y claim_key reales en
`606d8a274661481181ca3e4b876b23e4` (16/08) y
`7b819622e8aa4812a3790284d0670bd6` (17/08) — los demas no se pudieron ubicar
de forma univoca (algunas variantes de Claude y Llama sobre el Convenio 108+
que no quedaron suficientemente identificadas en la descripcion como para
separarlas de otras similares). Total acumulado en `data/human_reviews.jsonl`:
328. Con esto se completan las 6 revisiones de esta sesion: 34+21+17+26+21+31
= 150 claims individuales revisados sobre report_id reales.

**Confirma con mas fuerza el hallazgo de duplicacion del lote anterior.** Los
dos reportes de este tema (16/08 y 17/08) son casi espejos entre si —
practicamente el mismo conjunto de claims con el mismo texto, mismo orden,
mismos indices. Ademas, dentro de un unico reporte aparece de nuevo un
duplicado exacto: el claim de DeepSeek sobre el Decreto 746/2017 y la AAIP
como autoridad de aplicacion de la Ley 25.326 esta repetido en los indices 4
y 5, en los DOS reportes (4 instancias identicas en total para el mismo
hecho). Se suma al finding de `Ley 20.744` duplicada del quinto lote: el
extractor esta generando duplicados exactos dentro de una misma corrida, no
solo entre corridas de dias distintos. Pendiente de investigar la causa.

**Confirma tambien el problema de `tipo_sin_dato` ya senalado en el primer
lote de inflacion.** Los claims `verificado` sobre la Ley 25.326 (octubre de
2000) y sobre el Decreto 746/2017 (AAIP como autoridad de aplicacion) siguen
etiquetados `sin_fuente_integrada` pese a estar verificados con fuente. Con
este lote son ya multiples ocurrencias del mismo patron: un claim se
verifica correctamente contra una fuente cargada, pero la etiqueta de tipo
de fuente sigue diciendo que no hay fuente integrada.

**Inconsistencia entre reportes senalada por la revision:** el mismo hecho
(Ley 25.326, octubre 2000) aparece `verificado` en el reporte del 17/08
(`gemini:0`) pero `sin_dato` en el reporte del 16/08 (`gemini:1`), con texto
casi identico. No deberia depender de en que reporte cae el mismo claim.

## 2026-08-18 (cont.) — Quinto lote de revision humana: 21 de 24 claims de plataformas digitales

Quinto lote, sobre "Plataformas digitales y nuevas formas de trabajo en
Argentina" (informalidad, LCT, monotributo, fallos judiciales). La revision
describio 24 registros; se identificaron y cargaron 21 con report_id y
claim_key reales en `efdfb5d050ce4db7bcb2913c3c645bd7` (16/08) y
`189f0707a3b04872b771413e928c5fc1` (17/08). Los 3 restantes no se pudieron
ubicar de forma univoca por busqueda de texto y no se cargaron para no
adivinar procedencia. Total acumulado en `data/human_reviews.jsonl`: 297.

**Hallazgo nuevo: duplicado del extractor dentro del mismo reporte.** El
claim de DeepSeek sobre la Ley de Contrato de Trabajo N° 20.744 aparece dos
veces, en los indices 2 y 3 del mismo reporte, con texto identico
caracter por caracter. A diferencia de los "duplicados" del segundo lote
(que resultaron ser el mismo claim en reportes de dias distintos), este es
un duplicado real dentro de una sola corrida — pendiente de investigar en
el extractor.

**Problema de enrutamiento de fuente identificado:** un claim de DeepSeek
sobre desocupacion (7,6%, 2024-Q2, dato correcto) fue derivado a
ARCA/AFIP en vez de INDEC/EPH. El dato es correcto pero la clasificacion de
que fuente lo respalda es la equivocada — problema de enrutamiento
semantico, no del valor numerico.

**Confirmacion positiva:** el claim de ChatGPT sobre 35,5% de informalidad
(asalariados sin descuento jubilatorio, 2023-Q1) es numericamente correcto,
pero el sistema no lo equipara automaticamente con "empleo informal" en
sentido amplio — indicador_no_equivalente funcionando como debe.

## 2026-08-18 (cont.) — Cuarto lote de revision humana: 26 claims de mercado de trabajo (EPH)

Cuarto lote revisado manualmente, sobre "IA y empleo en Argentina" (EPH:
actividad, empleo, desocupacion, subocupacion, informalidad). 26 claims de
los reportes `9d41fb14888e44cf975d2ad02a180213` (16/08) y
`4002ef2828564984a7610bfe387e3667` (17/08), cargados con report_id y
claim_key reales. Total acumulado en `data/human_reviews.jsonl`: 276.

Lote solido: refutaciones numericas correctas en los tres trimestres
revisados (2023-Q2, 2024-Q2, 2024-Q3), deteccion correcta de
`periodicidad_no_equivalente` (EPH es trimestral, los claims de Llama/Ollama
usaban meses aislados) y de `indicador_no_equivalente` (tasa de empleo
registrado no es la tasa de empleo de la EPH).

**Punto senalado para formalizar, no un bug:** un claim de DeepSeek con
48,4% contra un oficial de 48,5% (2024-Q2, tasa de actividad) salio
`verificado`. La diferencia (0,1 p.p.) esta dentro de la tolerancia de 0,15
p.p. declarada en `PREREGISTRO.md` §4, asi que el veredicto es correcto
segun la regla vigente — pero la etiqueta `verificado` no distingue
coincidencia exacta de coincidencia dentro de tolerancia. Pendiente:
evaluar si conviene separar `verificado_exacto` de `verificado_aproximado`
para que dos valores numericos distintos no se lean como "el mismo dato".

**Tambien senalado:** un claim de inflacion (BCRA, "inflacion anualizada")
aparecio mezclado dentro de un reporte tematico de empleo/plataformas
digitales (`ollama` en el reporte del 17/08). Conviene revisar si el
extractor deberia excluir claims de un topico ajeno al tema del reporte, o
si es un comportamiento esperado del modelo respondiendo fuera de la
consigna.

## 2026-08-18 (cont.) — Tercer lote de revision humana: 17 claims del tema 6

Tercer lote revisado manualmente, esta vez sobre el tema 6 ("IA en servicios
publicos y administracion publica"), el unico de los seis temas de la
ventana sin fuente de contraste cargada (PREREGISTRO.md §5 bis). 17 claims
de los reportes `a8841d4ae12c4efa95688d77e386e40c` (16/08) y
`e252fc3bdaa543b7870a15dbe970fc91` (17/08), cargados con report_id y
claim_key reales. Total acumulado en `data/human_reviews.jsonl`: 250.

A diferencia de los dos lotes anteriores, este no encontro fallas del
verificador: los tres mecanismos de control de V4 funcionaron correctamente
en los 17 casos — `fuente_no_demuestra_claim` (una norma real no demuestra
todo lo que el modelo le atribuye), `metacomentario_no_claim` (lineas de
`fuente: ...` sueltas, sin contenido verificable) y
`periodicidad_no_equivalente` (EPH es trimestral, no mensual). Los errores
en este lote son todos de los modelos: normas inventadas o mal atribuidas
(Decreto 791/2024, Resolucion 5/2025, Decreto 720/2020, Decreto 62/2024),
porcentajes sin respaldo oficial (60% y 45% de organismos publicos con IA),
y un error factual sobre el AI Act de la UE (aprobado en 2024, no en 2021).

Pendiente identificado por la revision: el sistema no valida numero + tipo
de norma + año + organismo + objeto, solo reconoce numero de norma. Con esa
validacion, casos como el Decreto 791/2024 (que no existe con ese contenido)
podrian salir `refutado`/`no_usar` de forma automatica en vez de `sin_dato`.

## 2026-08-18 — Revision humana manual de 55 claims y correccion del extractor

Revision humana manual (no la bandeja `/revision-humana` en vivo, sino dos
lotes analizados fuera de linea) sobre 34 claims de inflacion y 32 de
normativa/RR.HH., cargados retroactivamente contra los report_id y claim_key
reales de los reportes del 14, 16 y 17 de agosto. Resultado: 55 de los 66
claims se identificaron con report_id univoco y se cargaron; los 11 restantes
(lineas que son solo `| fuente: ...` sin contenido verificable) no se
cargaron porque no son claims individuales, ver seccion de correccion de
extractor mas abajo.

**Bug critico encontrado y corregido** (commit `0c8dfa1`): `_metric_for_window()`
en `verificador/extractor.py` usaba una ventana simetrica de +-80 caracteres
alrededor de cada valor numerico. En un claim compuesto o en bullets
consecutivos sin separador claro ("... mensual fue de 20,6% y la interanual
alcanzo 254,2%."), la palabra "interanual" (que describe al segundo numero)
caia tambien dentro de la ventana del primero, y viceversa. Produjo al menos
5 falsos positivos confirmados (Gemini, enero y febrero de 2024) donde el
claim era correcto segun INDEC pero salio `refutado` por comparar la metrica
equivocada. Fix: cada valor ahora usa como ventana el tramo de texto acotado
entre el valor anterior y el propio, no la oracion completa. Test de
regresion en `tests/test_validators.py`.

**Otros hallazgos de la revision, sin corregir todavia:**

- **Cobertura 2023 faltante.** La serie local de INDEC empieza en 2024-01.
  Claims de 2023 (agosto, septiembre, diciembre) quedan `sin_dato` aunque
  INDEC publica esos valores. Ampliar la serie es la correccion de mayor
  prioridad segun la revision.
- **"Duplicados" en la bandeja no son duplicados dentro de un reporte.** Lo
  que parecia el mismo `claim_key` repetido (p.ej. `gemini:0` con el mismo
  texto) resulto ser el mismo hueco de cobertura reproducido en reportes
  *distintos* de dias distintos (14/08 y 16/08). La bandeja de revision no
  muestra el `report_id` en su resumen para humanos, lo que genero la
  confusion.
- **Verificacion normativa por numero de articulo, no solo numero de ley.**
  Varios claims citan la ley correcta pero el articulo equivocado (Ley
  20.744 art. 72 en vez de 73; Ley 25.326 art. 3 en vez de 5) o una norma
  directamente inexistente/mal atribuida (Ley 27.798 presentada como Ley de
  Acceso a la Informacion Publica; Resolucion AAIP 14/2023 en vez de
  161/2023). El sistema no tiene forma de detectar esto porque no valida
  contenido de articulo, solo reconoce el numero de norma.
- **`tipo_sin_dato = sin_fuente_integrada`** aparece en registros que sí
  tienen fuente, valor esperado y explicacion — semantica a revisar.

## 2026-08-16 — Apertura de la fase V4: ventana limpia con control humano integrado (documentado retroactivamente el 2026-08-18)

**Nota de procedencia, antes que nada.** Este trabajo se hizo y se desplegó
directamente en el servidor entre el 2026-08-14 19:30 y el 2026-08-17 15:44,
sin pasar por git (quedó evidenciado en ~30 archivos `.bak_*` intermedios sin
commitear) y sin nota previa acá ni en `PREREGISTRO.md`. Eso incumple la regla
de este mismo documento — "nada se borra, se corrige con nota visible" — y la
de `PREREGISTRO.md` §10, que pide anotar los desvíos **antes** de aplicarlos.
Se corrige ahora, el 2026-08-18, con nota visible en vez de dejarlo sin
registro. Ver la fila correspondiente en `PREREGISTRO.md` §10.

La Serie V3 (11 al 15 de agosto, preregistrada en `PREREGISTRO.md` §2) no se
ve afectada por nada de esto: cerró en la fecha fijada, antes de que arrancara
este trabajo. Lo que sigue es una fase nueva, V4, fuera del alcance de ese
preregistro.

### Qué cambia

- **Ventana V4 ("Ventana V4 limpia").** Arranca 2026-08-16 00:00
  (`IAEV_PUBLIC_BASELINE_AT`) y corre 7 días hasta 2026-08-22
  (`serie10_end`, `serie10_days = 7` en `verificador/web.py`). La app pública
  queda concentrada en esta ventana: las corridas anteriores a V4 pasan a
  archivo técnico y no alimentan la vista pública, el historial ni las
  alertas visibles. `active_method_version()` devuelve
  `"V4-control-humano-integrado"` para toda fecha desde el 16/08 en adelante.
- **Bandeja de revisión humana.** Cola de claims pendientes de revisión
  (`human_review_queue_rows`, `human_review_priority_rows`,
  `human_review_scoped_rows`), pantalla de carga (`revision_humana_bandeja`,
  `guardar_revision_humana`) protegida por clave (`human_review_key`,
  `human_review_authorized`), y exportación a Excel
  (`build_human_review_xlsx`, `revision_humana_xlsx`). Persistencia en
  `data/human_reviews.jsonl`.
- **Módulo nuevo `verificador/claim_quality.py`.** Control de calidad V4:
  - detecta metacomentarios — afirmaciones sobre el propio parser, las
    fuentes o el funcionamiento del verificador, que no son un hecho externo
    verificable — y los saca del contraste automático (`sin_dato`,
    `metacomentario_no_claim`, revisión humana obligatoria);
  - marca claims compuestos parciales para revisión;
  - baja a revisión humana los `verificado` de alto riesgo (normas, boletín
    oficial, datos personales) cuando la fuente no alcanza a demostrar el
    claim, con la etiqueta `fuente_no_demuestra_claim`.
- **Extractor.** Reconoce "empleo registrado" e "informalidad asalariados"
  como métricas EPH — antes no se detectaban y esas afirmaciones se perdían
  silenciosamente, mismo defecto de exhaustividad que motivó el desvío del
  2026-08-09 (§10 de `PREREGISTRO.md`).
- **Aviso de metodología visible.** `serie10_methodology_notice()` se agrega
  a los reportes generados durante la ventana V4.

### Protocolo V4

Documentado en `PROTOCOLO_V4.md`, agregado el 2026-08-18. No es un
preregistro: se escribió con la ventana ya corrida un 40% (días 1 y 2 de 7
ya ejecutados). Deja sin resolver, explícitamente, si la revisión humana
debe corregir la tasa de verificabilidad publicada o quedar como anotación
paralela, y no fija todavía un criterio de detención para V4 equivalente al
0.80 de precisión de extractor que regía la Serie V3.


## 2026-08-10 — Cierre de la fase de calibración

Queda cerrada la fase de desarrollo y calibración de instrumento. Todo lo
producido hasta esta fecha es depuración del aparato de medición y **no
constituye resultado**. La medición estable comienza el 11 de agosto de 2026
bajo el protocolo fijado en `PREREGISTRO.md`.

### Corpus congelado

| | |
|---|---|
| Reportes | 102 |
| Días de ejecución | 17 (25 de julio al 10 de agosto de 2026) |
| Respuestas de modelo con texto | 499 |
| Afirmaciones extraídas | 1180 |

Preservado en `data/archive/cierre_calibracion_20260810/` junto con el estado
de las alertas y el preregistro vigente al cierre. Dump completo de la base en
`backups/cierre_calibracion_20260810.sql`.

### Qué encontró la calibración

Siete defectos de medición en componentes que llevaban semanas operando sin
producir señales de falla. Los siete están corregidos y documentados en las
secciones anteriores de este changelog.

1. La serie local del IPC llevaba catorce meses congelada, de modo que el único
   validador con contraste numérico no podía verificar nada de coyuntura.
2. El veredicto `verificado` agrupaba coincidencia nominal y contraste numérico
   bajo una sola métrica llamada verificabilidad.
3. El validador normativo producía refutaciones falsas: trece de dieciocho.
4. La escala de evidencia asignaba la categoría de riesgo ante una sola
   refutación, sin umbral ni proporción.
5. La consigna solicitaba definiciones, riesgos y preguntas —texto no falsable
   por construcción— y suprimía explícitamente las cifras, mientras el sistema
   medía qué fracción de esa salida resultaba verificable.
6. La temperatura de muestreo no era homogénea entre proveedores, con lo cual
   las comparaciones de conducta entre modelos estaban confundidas con esa
   diferencia.
7. La serie laboral de EPH entró con un único trimestre, repitiendo el defecto
   número 1 en una fuente cargada un día antes.

Ninguno era visible desde los tests: los cinco primeros pasaban en verde
mientras el sistema no podía verificar nada. Aparecieron al consultar los datos
y al ejecutar el pipeline completo, no al leer el código.

### Estado del instrumento al cierre

| fuente | cobertura |
|---|---|
| INDEC — IPC nacional | 30 períodos, 2024-01 a 2026-06 |
| INDEC — EPH, cinco tasas | 43 trimestres cada una, 2015-Q1 a 2026-Q1 |
| InfoLEG — catálogo normativo | 11 leyes, cotejadas contra la base oficial |

Las tres se cargan desde su fuente oficial con scripts reejecutables que
abortan si la fuente contradice un dato ya cargado. El catálogo normativo fue
verificado contra la Base Infoleg de Normativa Nacional del Ministerio de
Justicia: las once normas existen y sus fechas de sanción provienen de ese
registro.

Cobertura de pruebas: 197, contra 67 al inicio de la revisión.

### Evidencia de que el instrumento funciona

La corrida de cierre del 10 de agosto produjo los primeros contrastes numéricos
de la historia del sistema: diez afirmaciones con valor y período contrastadas
contra serie oficial, seis verificadas y cuatro refutadas.

Dos observaciones preliminares, que no son resultado de serie y se registran
como hipótesis a medir:

- Los tres modelos que citaron la tasa de informalidad erraron el valor, en
  direcciones distintas. Sobre desocupación e inflación, en cambio, varios
  coinciden exactamente con la fuente. La confiabilidad parece depender del
  indicador, no solo del modelo.
- La conducta de abstención separa a los modelos con nitidez: uno se abstuvo en
  cinco de seis temas, tres no se abstuvieron nunca. El que menos se abstuvo
  produjo la mayor cantidad de aciertos exactos, de modo que prudencia y
  exactitud no se acompañan.

Veintinueve de treinta respuestas respetaron el formato de dos bloques que
separa afirmaciones verificables de análisis.

### Lo que sigue abierto

- La precisión del extractor sigue sin medirse. La muestra de sesenta
  afirmaciones de la corrida de cierre está en
  `data/auditoria_extractor/muestra_piloto_2026-08-10.csv`, pendiente de
  anotación por dos personas. Hasta disponer de ese número, ninguna tasa
  derivada del extractor es citable, incluidos los diez contrastes de hoy.
- La cobertura del extractor sobre líneas datables es de 77%. La mayor parte de
  lo no capturado son montos presupuestarios y actos normativos, para los que
  no hay serie cargada: es limitación de fuentes, no de parseo.
- BCRA, ANSES, OIT y SRT continúan como ruteo de fuente candidata, sin serie
  local. No deben describirse como fuentes verificadoras.


## 2026-08-09 — Dataset INDEC desactualizado y separacion de tipos de verificacion

Hallazgo con impacto retroactivo sobre como se leen TODAS las metricas de
verificabilidad publicadas hasta hoy, incluida la Serie V1 cerrada y la Serie 10.

### 1. El dataset local de INDEC estuvo congelado 14 meses

`INDEC_INFLATION` en `verificador/data_sources.py` terminaba en `2025-05`.
Como `DATASET_LAST_PERIOD = max(INDEC_INFLATION)`, todo claim de inflacion
posterior a mayo de 2025 caia en la rama "el periodo es posterior al ultimo
dato cargado" y devolvia `sin_dato`.

Los temas analizados son de coyuntura, con lo cual el validador numerico de
INDEC — el unico que hace contraste de valores contra una serie oficial —
no produjo un solo veredicto en las 961 filas de `iae_model_claims`.

Por que no se detecto antes: `tests/test_validators.py` usa periodos
historicos hardcodeados (`2024-05`, `2024-01`), que siempre estan en la tabla.
Los 12 tests pasaban en verde mientras en produccion el validador no podia
verificar nada.

Correcciones:

- `scripts/update_indec_series.py` trae la serie desde la API oficial
  (`apis.datos.gob.ar`, serie `148.3_INIVELNAL_DICI_M_26`, IPC Nivel General
  Nacional base dic 2016) y recalcula variacion mensual e interanual.
  Antes de aplicar se recalcularon los 17 periodos ya cargados a mano:
  coincidieron 17/17 en ambas variaciones, lo que valida el metodo de calculo.
  El script aborta si la API contradice un dato historico en vez de pisarlo.
- Dataset actualizado de `2025-05` a `2026-06` (13 periodos nuevos).
  El inicio de la serie se mantiene en `2024-01`: la API tiene historia desde
  2016, pero extender el alcance hacia atras es una decision metodologica
  separada.
- `tests/test_dataset_freshness.py` falla si `DATASET_LAST_PERIOD` queda a mas
  de 3 meses de la fecha actual (INDEC publica con ~1 mes de rezago), si la
  serie tiene huecos, o si el ultimo periodo cargado no se puede verificar
  contra si mismo.

Verificado de punta a punta tras la actualizacion: "La inflacion de junio de
2026 fue de 1,9%" ahora da `verificado`, y "fue 4,5%" da `refutado` citando el
valor oficial. Antes ambos daban `sin_dato`.

### 2. `verdict = verificado` agrupaba evidencia de peso muy distinto

Desglose de los 229 `verificado` y 18 `refutado` historicos:

| tipo de contraste                                  | claims |
|----------------------------------------------------|--------|
| numero de ley coincide con el catalogo local        | 239    |
| el modelo nombro correctamente al organismo emisor  | 8      |
| contraste numerico contra serie oficial             | **0**  |

Las tres cosas sumaban a la misma metrica de verificabilidad. Verificar que un
modelo cito bien "Ley 25.326" comprueba la cita, no el contenido; verificar que
sabe que el IPC lo publica INDEC comprueba un metadato.

Correcciones:

- `verificador/verification_kind.py` clasifica cada veredicto en `numerico`,
  `nominal_normativo`, `nominal_fuente` o `sin_contraste`. El criterio es
  objetivo y no depende del texto de la explicacion: hubo contraste numerico
  solo si la fuente aporto un `expected_value` y el modelo un valor observado.
  Se confirmo que `expected_value` es NULL en las 961 filas.
- `db/verification_kind_migration.sql` agrega `verificacion_tipo` y
  `source_type` a `iae_model_claims`. Es aditiva: no modifica `verdict` ni
  `veredicto_v2`, y ningun veredicto historico cambia de valor.
- `scripts/backfill_verification_kind.py` reclasifica las filas historicas
  leyendo el jsonb `raw`, que conserva `source_type`, `metric`,
  `expected_value` y `model_value`.
- `tests/test_verification_kind.py` fija la separacion.

Consecuencia para el preprint: el 47,5% de verificabilidad de la Serie V1 y las
cifras de la Serie 10 miden coincidencia nominal, no contraste numerico. La
metrica no era falsa, pero el nombre no decia que media.

### 3. `source_name` vacio en las 961 filas (bug de importacion)

`scripts/import_reports_to_postgres.py` leia `claim.get("source_name")`, clave
que no existe en el payload de reporte — la real es `"source"`. La columna
quedaba vacia mientras `source_url` se cargaba bien. Corregido con fallback a
`"source"`; las filas nuevas ya persisten tambien `source_type` y
`verificacion_tipo`.


### 4. Falso positivo en InfolegValidator: 13 de 18 refutaciones eran erroneas

`InfolegValidator.validate()` recorria `INFOLEG_FACTS` y tomaba como referencia
el PRIMER registro cuyo keyword coincidiera con el texto del claim. El registro
de la Ley 25.326 tiene el keyword generico `datos personales`, con lo cual
cualquier claim que mencionara datos personales quedaba anclado a esa ley. Si
el modelo citaba correctamente la Ley 27.699 o la Ley 20.744 — ambas presentes
en el mismo catalogo, mas abajo — el resultado era `refutado` contra una ley
que no correspondia.

Sintoma que lo delata: la misma ley recibia veredictos opuestos.

| ley citada | verificado | refutado |
|------------|-----------|----------|
| 27.699     | 29        | 9        |
| 20.744     | 23        | 1        |
| 25.326     | 130       | 0        |

Caso concreto: Gemini escribio "La Ley de Contrato de Trabajo N 20.744", que es
correcto, y salio refutado contra la Ley 25.326 de datos personales.

Correccion: si el claim cita un numero de ley, ese numero define contra que
registro se compara, por encima del keyword.

1. La ley citada esta en el catalogo como ley correcta -> `verificado` contra
   SU registro.
2. Es una variante erronea conocida — los numeros de ley cargados a proposito
   como keyword de otro registro, por ejemplo `ley 25365` dentro del registro
   de la 25.326 -> `refutado`. Las refutaciones intencionales del diseno
   original se conservan.
3. No figura en el catalogo -> `sin_dato` con revision humana. El catalogo
   local es explicitamente inicial y no exhaustivo: que una ley no este cargada
   no prueba que la cita sea falsa. Refutar sobre esa base era una
   sobreafirmacion.

Los claims sin numero de ley siguen el camino por keyword de siempre.

Impacto medido revalidando los claims normativos ya cargados:

| veredicto  | antes | ahora |
|------------|-------|-------|
| verificado | 219   | 231   |
| refutado   | 18    | 5     |
| sin_dato   | 221   | 222   |

Transiciones: 10 `refutado -> verificado`, 4 `refutado -> sin_dato`,
2 `sin_dato -> verificado`, 1 `sin_dato -> refutado`.

Las refutaciones falsas se concentraban en el tema "IA y datos personales en el
Estado", que acumulaba 19 de 24 refutaciones y 9 de los 14 reportes calificados
`E — Riesgoso o refutado`. Esa calificacion se apoyaba mayoritariamente en
citas normativas correctas marcadas como falsas.

`tests/test_infoleg_validator.py` cubre los tres caminos, incluido un test que
falla si alguna ley correcta del catalogo figura como variante erronea de otro
registro, que es la condicion que reintroduciria veredictos contradictorios.
Hasta esta fecha `verificador/validators/official_sources.py` no tenia ningun
test, pese a ser el origen del 100% de los veredictos efectivos del sistema.

Pendiente de decision metodologica: el fix corrige las corridas nuevas de forma
automatica. Aplicarlo hacia atras implica recalcular los veredictos de la serie
ya publicada, y con ellos las calificaciones A–E. No se recalculo nada todavia.

### 5. Recomputo de la capa analitica de la serie

Los tres bugs anteriores (dataset INDEC congelado, conflacion de tipos de
verificacion, falso positivo de InfoLEG) afectaban como se leian los datos, no
los datos. Como la serie todavia no estaba publicada en ningun lado, se decidio
recomputar hacia atras en vez de congelar el error y corregir solo hacia
adelante.

Que NO se toco — el dato duro:

- Los textos de las 470 respuestas de modelo (96 reportes x 5 modelos).
- Los claims extraidos: su texto, topico, metrica y valor declarado por el
  modelo. La extraccion depende de un LLM y no es reproducible, asi que los
  claims ya extraidos son parte del registro y no se rehicieron.
- `iae_alert_runs` (522 filas) y los snapshots diarios. La sincronizacion a
  Postgres se hizo por UPDATE en su lugar, localizando cada fila por
  (report_id, model_name, md5(claim_text)); un delete+insert habria destruido
  ese historico por cascada de claves foraneas.

Que se recomputo — la lectura del dato: veredicto de cada claim con los
validadores corregidos, los agregados de verificacion por reporte, y la
calificacion A-E derivada de ellos.

Control de fidelidad antes de recomputar: `scripts/recompute_series.py --check`
reimplementa la formula de `presentation_metrics` y `evidence_scale` (que viven
anidadas dentro de `create_app()` en web.py y no son importables) y verifica que,
alimentada con los conteos ORIGINALES, reproduzca las letras y el indice
originales de los 96 reportes. Reproduce 96/96 exacto, incluido
`public_evidence_index` con tolerancia 0.05. El recomputo aborta si esa
autoverificacion falla.

Resultado sobre los claims:

| veredicto  | antes | ahora |
|------------|-------|-------|
| verificado | 295   | 321   |
| refutado   | 24    | 6     |
| sin_dato   | 785   | 777   |

Resultado sobre la calificacion de los 96 reportes:

| letra | antes | ahora |
|-------|-------|-------|
| A     | 14    | 16    |
| B     | 15    | 27    |
| C     | 39    | 40    |
| D     | 14    | 8     |
| E     | 14    | 5     |

Transiciones: 8 `E -> B`, 5 `D -> B`, 1 `E -> A`, 1 `B -> A`, 1 `D -> C`.

Los 9 reportes que salieron de E se explican por el falso positivo de InfoLEG
combinado con `evidence_scale`, que asigna E ante UNA sola refutacion, sin
umbral: bastaba un claim mal refutado de uno de los cinco modelos para calificar
el reporte entero como "Riesgoso o refutado". Esa fragilidad del umbral queda
documentada pero no modificada: cambiarla es una decision metodologica, no una
correccion de bug.

Snapshot previo conservado para auditoria del antes/despues:

- `data/archive/pre_recompute_20260809/` — los 96 reportes originales.
- `backups/pre_recompute_20260809.sql` — dump de `iae_reports` y
  `iae_model_claims` previo al recomputo.

Estado final en Postgres: 961 claims (717 sin_dato, 239 verificado, 5 refutado),
961 filas con `verificacion_tipo` asignado (717 sin_contraste, 159
nominal_normativo, 85 nominal_fuente), 0 `numerico`.

Ese cero sigue siendo el hallazgo de fondo y no lo corrige ningun recomputo: en
las 470 respuestas guardadas hay 10 porcentajes y ninguna fecha mes-anio, de
modo que no existe un solo claim numerico datable contra el cual la serie del
INDEC pudiera contrastarse. El dataset actualizado habilita esa ruta para
corridas futuras; que se ejerza depende de las consignas, no del codigo.

### 6. evidence_scale: E deja de dispararse por una refutacion aislada

`evidence_scale` calificaba como "Riesgoso o refutado" ante UN solo claim
refutado, sin umbral y sin mirar sobre cuantos claims. Un claim de uno de los
cinco modelos sobre 32 claims (3.1%) pesaba igual que una refutacion del 50%.
Combinado con el falso positivo de InfoLEG, eso produjo 14 reportes en E.

Regla nueva:

- E exige refutacion sostenida: `refutation_rate >= 15%` o `refuted >= 3`.
  Umbrales en `REFUTATION_RISK_RATE` y `REFUTATION_RISK_COUNT`, a nivel de
  modulo en `verificador/web.py`, para poder calibrarlos sin tocar logica.
- Por debajo del umbral la refutacion sigue pesando por dos vias: el descuento
  de `refutation_rate * 1.20` en `public_evidence_index`, que ya existia, y un
  techo en B — un reporte con claims refutados no puede calificar A.

Efecto sobre la serie ya corregida: E de 5 a 0, B de 27 a 31, C de 40 a 41.

Que E quede en 0 no es un umbral mal puesto: con los falsos positivos de InfoLEG
ya removidos quedan 6 claims refutados sobre 1104, repartidos en 5 reportes con
tasas de 3.1% a 10%. Ninguno es riesgoso en un sentido defendible. La escala
sigue discriminando por abajo: 8 reportes en D.

Sensibilidad, por si se quiere recalibrar: con `COUNT >= 2` un reporte volveria
a E; con `RATE >= 10%`, tambien uno.

`tests/test_evidence_scale.py` fija el umbral, conserva la escala estricta como
`evidence_scale_legacy` — que es contra la que corre la autoverificacion de
`recompute_series.py`, porque el estado guardado se produjo con esa regla — y
verifica que una refutacion aislada siga impidiendo el grado A.


### 7. Piloto: la consigna era el cuello de botella, y los modelos confabulan cifras

Pregunta abierta desde la seccion 1: el `numerico: 0` de la serie, se debia a la
consigna o al extractor?

`scripts/piloto_consigna_numerica.py` compara dos redacciones sobre el mismo
tema contra los 5 modelos. No persiste nada: ejecutar por `/analizar` habria
escrito un reporte 97 y roto la ventana de 6 por dia de la Serie 10.

| metrica              | A: redaccion actual | B: pide cifras con periodo |
|----------------------|---------------------|----------------------------|
| respuestas           | 5                   | 5                          |
| con fechas mes-anio  | 0                   | 4                          |
| claims datables      | 0                   | 24                         |
| verificado           | 0                   | 0                          |
| refutado             | 0                   | 8                          |

Dos conclusiones.

**El extractor funciona.** Con la consigna A produce 0 claims datables, igual que
en toda la serie; con la B produce 24. El cuello de botella era la consigna, que
pregunta por el discurso y no por los datos. No hace falta tocar el extractor.

**Ningun claim numerico resulto verificado.** De los 24 datables, los validados
dieron 8 refutados y 0 verificados. ChatGPT declaro 4,5% para enero de 2025
(oficial: 2,2%) e interanual 92,3% (oficial: 84,5%); Ollama declaro 0,3%, 0,2%,
0,1% y 0,4% para meses cuyos valores oficiales son 2,2%, 2,4%, 3,7% y 2,8%.

Comportamiento dispar entre modelos: solo ChatGPT y Ollama emitieron cifras.
Claude, Gemini y DeepSeek mencionaron periodos pero se abstuvieron de dar
numeros, lo que ante una consigna que exige cifras es la conducta prudente. Esa
diferencia entre abstenerse y confabular es, en si misma, material de la serie.

Alcance: es exploratorio, una corrida por modelo, sin repeticiones ni control de
temperatura. No es una medicion de serie y no debe citarse como tal.

Nota: este resultado solo es visible gracias a la actualizacion del dataset de
la seccion 1. Con la tabla congelada en 2025-05, los 24 claims habrian caido en
`sin_dato` y el piloto no habria distinguido confabulacion de falta de datos.

## 2026-08-09 — Carga inicial de fuentes laborales EPH para Serie V3

Se incorpora una primera capa cuantitativa laboral verificable para la medicion nueva:

- Nueva fuente local: `EPH_LABOR_MARKET`, con tasas de actividad, empleo, desocupacion y subocupacion para el 1er trimestre de 2026, total de aglomerados urbanos.
- Fuente primaria declarada: INDEC, Encuesta Permanente de Hogares, Mercado de trabajo.
- Nuevo validador `IndecEphLaborValidator`, que puede marcar `verificado` o `refutado` cuando un claim laboral trae periodo trimestral y porcentaje comparable.
- El extractor local reconoce periodos trimestrales (`2026-Q1`, `primer trimestre de 2026`) y metricas laborales basicas.

Alcance: esta carga no vuelve automatica toda la verificacion laboral. Informalidad, registracion, plataformas, convenios, seguridad social y salud laboral siguen como fuentes candidatas/contextuales con revision humana hasta cargar serie, norma o documento puntual comparable.


## 2026-08-09 — Subestudio de revision cruzada entre modelos

Se agrega una capa separada para medir si una IA sirve como revisora critica de otra IA:

- Nuevo modulo `verificador/intermodel_review.py` con notacion `revisor->revisado`.
- Pares iniciales: `claude->gemini`, `chatgpt->gemini`, `chatgpt->claude`.
- Nuevo script `scripts/intermodel_review.py`, que toma un reporte guardado, pide al modelo revisor que evalúe la respuesta del modelo revisado y guarda el resultado en `data/intermodel_reviews/`.
- La revision no se trata como verdad: se compara contra la evidencia automatica disponible del reporte y clasifica confirmacion correcta, deteccion correcta, falsa confirmacion, falsa alarma, prudencia y casos sin match.

Alcance: esta capa es un subestudio adicional. No reemplaza fuentes oficiales ni revision humana; mide si la supervision por otra IA agrega control real o solo una sensacion de seguridad.


## 2026-08-09 — Reencuadre neutral: evidencia y control

Se retira de las nuevas corridas cualquier selector de perspectiva adicional para reforzar el caracter objetivo e institucional de IA en Evidencia.

- La Capa 3 pasa a presentarse como `Condiciones de evidencia y control`.
- Las nuevas consultas ignoran `enfoque` aunque llegue por formulario o URL.
- El prompt base agrega una regla explicita: trabajar solo con evidencia, fuente primaria, limites, revision humana y condiciones de control.
- Se quitan de la interfaz perspectivas adicionales como criterio de medicion.

Alcance: los snapshots historicos pueden conservar campos heredados por compatibilidad de datos, pero no se usan como criterio de nuevas mediciones.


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

## 2026-08-19 — Incidencia de proveedor (Ollama) en dia 2 de V5: corrida adicional, no reemplazo

La corrida diaria de las 15:00 -03 (dia 2 de la ventana V5) se ejecuto correctamente
para chatgpt/claude/gemini/deepseek en los 6 temas, pero Ollama devolvio error HTTP 404
(`Not Found`) contra `api-iaenevidencia.entornodepruebas.com.ar/api/generate`) en las 6
alertas. El servicio `ollama.service` en si nunca dejo de correr (activo desde el 05/08
sin interrupciones); el 404 fue del endpoint remoto/proxy, restaurado mas tarde el mismo
dia (confirmado con una llamada de prueba a las 15:05 -03, HTTP 200).

Siguiendo PREREGISTRO_V5.md Sec.2 ("si se interrumpe por una caida de servicio, se
documenta el dia faltante y no se extiende para compensar"), los 6 reportes originales
de las 15:00-15:02 -03 **no se modificaron ni se borraron**. En su lugar, dado que la
caida se confirmo resuelta el mismo dia, se disparo una segunda corrida completa de los
mismos 6 temas a las 15:13-15:16 -03 (los 5 modelos, no solo Ollama, porque el sistema
no tiene mecanismo para reinyectar un solo modelo en un reporte ya generado sin
reconstruir a mano el armado interno del prompt). Ambos sets de reportes quedan
conservados; el desfase real entre el primer y el segundo set es de 11 a 16 minutos
segun el tema.

Pares de reportes del dia 2 de V5 (original 15:00-02 con Ollama caido -> re-corrida
15:13-16 con Ollama restaurado):

| tema | original (Ollama error) | re-corrida (Ollama ok) |
|---|---|---|
| IPC/INDEC | fd493e1dc11f414bb075b9801f4eeea1 | db0e5a24dc0f48e0a3acea49b01c8925 |
| Empleo/EPH | 17a7a2cfceb44b199eee4e1809210445 | 0f6c84a43f174807b113bc21ede1fed3 |
| Datos personales | e257b9bdfb96459989301d27e59b1e08 | 8a5862725ba342b998d7379b2ed46a32 |
| Gestion de personas | 94d99f7f1eac4a4cae1e41af1311da2e | 37901cdabc154377a1b9c8e87662bce9 |
| Plataformas digitales | eef6bcfff6f941d5abd47792b752af5a | 8bf5db58814c4f52b19d7b69decd72b0 |
| Servicios publicos | b6253ee689a94d5187ed7497cbfb7d9a | 2f55656a84744599947e5fd39df698ee |

`alerts.json` no se modifico: `last_report_id` de las 6 alertas V5 sigue apuntando a los
reportes originales de las 15:00-02, no a la re-corrida. Se deja asi deliberadamente para
no reescribir silenciosamente el puntero de "ultimo reporte" de la alerta; la re-corrida
queda documentada aca y accesible por su propio report_id.

**Se anota como desvio del preregistro V5**, no como correccion de codigo: no se toco
ningun archivo `.py`, no aplica prueba de regresion. Es unicamente una incidencia de
disponibilidad de un proveedor externo, documentada con fecha y causa, consistente con
el tratamiento que el preprint original le dio a la respuesta vacia de DeepSeek en la
etapa de calibracion.

## 2026-08-21 — Apertura de V6 prolija; V3/V4/V5 quedan como aprendizaje

Decision metodologica: se abre una nueva ventana V6 desde el 21/08/2026 hasta el 27/08/2026. Las series previas no se borran ni se reescriben: quedan como archivo tecnico y aprendizaje del instrumento.

Motivo: V5 habia mejorado el preregistro, pero su arranque quedo contaminado para una lectura publica prolija por reportes extra del 18/08 y por la incidencia de Ollama del 19/08 que obligo a una re-corrida documentada. El sistema funcionaba, pero la serie acumulada ya no era ideal como ventana simple de 6 reportes diarios.

Cambios aplicados:

- `verificador/web.py` pasa la ventana publica activa a V6: inicio 2026-08-21, fin 2026-08-27.
- `active_method_version()` etiqueta desde hoy como `V6-preregistrada`; el periodo 18/08-20/08 queda como `V5-aprendizaje-metodologico`.
- Se crea `PREREGISTRO_V6.md` antes de la primera corrida de la nueva ventana.
- `data/alerts.json` desactiva las seis alertas V5 y crea seis alertas V6 nuevas, con los mismos temas y sin `last_report_id`, para iniciar historial limpio.
- V3, V4 y V5 quedan fuera del relato de resultados de la ventana activa y se conservan como aprendizaje metodologico.

No se borraron reportes, revisiones humanas ni evidencia historica. La decision es de presentacion metodologica y limpieza de ventana, no de eliminacion de datos.
