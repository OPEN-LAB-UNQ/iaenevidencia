# Protocolo V4 — CERRADO el 2026-08-18 (dia 3 de 7)

**Estado: detenido.** La tasa de reversion de veredicto definitivo llego a
7,19%, por encima del umbral del 5% fijado en §3. Se aplico la regla que
este mismo documento establece: la serie se detiene y se investiga la
causa antes de seguir acumulando dias. `verificador-alerts.timer` esta
deshabilitado desde el 2026-08-18; no corren mas alertas automaticas hasta
reactivarlo a mano, despues de investigar el gap de `InfolegValidator`
detectado en la supervision final (ver CHANGELOG.md, entrada "Se detiene
V4"). Los datos generados (16-18 de agosto) quedan intactos, como registro
de calibracion, igual que la V3.

Todo lo que sigue debajo es el protocolo tal como se fue escribiendo
mientras V4 corria — se conserva sin editar, como corresponde a este
proyecto, con esta nota de cierre agregada arriba.

**Decision final sobre V4 (2026-08-18, con el usuario, despues de corregir
el gap de InfolegValidator):** V4 queda cerrada tal como esta, no se
reactiva el timer para sumarle mas dias. Motivo: V4 ya se preregistro a
mitad de camino y corrio dos dias y medio con un gap real sin corregir;
extenderla ahora, aunque sea con el codigo ya arreglado, repetiria el
mismo patron de cambiar alcance o reglas sobre una serie en curso en vez
de fijarlo antes de empezar. V4 queda como segundo registro de
calibracion, igual que V3. La proxima fase (V5) se preregistra completa
antes de la primera corrida — ver `PREREGISTRO_V5.md`.

---

# Protocolo V4 — no es un preregistro

**Esto no es un preregistro en el sentido estricto.** La ventana V4 arrancó el
2026-08-16 y este documento se escribe el 2026-08-18, con la ventana ya
corrida en un 40% (días 1 y 2 de 7 ya ejecutados y publicados). Un
preregistro fija criterios *antes* de ver datos; esto los fija *después* de
que el sistema ya venía corriendo bajo un protocolo que solo existía en
código, sin escribir. Se documenta igual, con nota visible, en vez de dejarlo
sin registrar — ver `PREREGISTRO.md` §10 y `CHANGELOG.md` (entrada
2026-08-16). Al redactar esto no se consultaron los resultados de los días 16
y 17 — se leyó únicamente el código y su estructura, no la base de datos ni
los reportes generados — pero la sola existencia de datos ya corridos bajo
este protocolo lo saca de la categoría de preregistro.

**Si estos días (16 al 22 de agosto) se citan en el nuevo preprint, hay que
decir esto ahí:** el protocolo de V4 se fijó por escrito 3 días después de
haber empezado a correr, no antes.

---

## 1. Qué hereda de la Serie V3 sin cambios

Confirmado contra el código (no contra el preregistro anterior, por si hubo
desvíos no documentados):

- Pregunta, encuadres (`sin_encuadre`, `justicia_social`, `libertaria`,
  `eficiencia_administrativa`) y tolerancia numérica (0.15 p.p.) — sin
  cambios en `verificador/validators/`.
- Los 5 modelos de gama económica (`gpt-4o-mini`, `claude-haiku-4-5`,
  `gemini-3.5-flash`, `deepseek-v4-flash`, Llama local) — sin cambios en
  `verificador/config.py`.
- Las tres fuentes de contraste con datos cargados (INDEC IPC, INDEC EPH,
  InfoLEG) — sin cambios de cobertura detectados en este diff.

## 2. Qué cambia en V4

- **Ventana.** 2026-08-16 a 2026-08-22, 7 días corridos
  (`serie10_days = 7`, `serie10_end` en `verificador/web.py`). La app pública
  se concentra en esta ventana; lo anterior a ella queda como archivo técnico
  y no alimenta vista pública, historial ni alertas visibles
  (`IAEV_PUBLIC_BASELINE_AT`, por defecto 2026-08-16 00:00).
- **Extractor.** Reconoce ahora "empleo registrado" e "informalidad
  asalariados" como métricas EPH, que antes se perdían silenciosamente.
  **Consecuencia a declarar:** cualquier comparación de volumen o cobertura
  de claims entre V3 (11-15 ago) y V4 (16-22 ago) está confundida por este
  cambio de extractor — una diferencia entre ventanas puede ser cambio de
  conducta de los modelos o puede ser que V4 simplemente detecta más de lo
  que ya decían. No se puede separar una causa de la otra con los datos
  actuales.
- **Capa de revisión humana asistida por IA.** Cola de claims marcados
  `requires_human_review` (bandeja en `/revision-humana`, persistida en
  `data/human_reviews.jsonl`). Se deriva a bandeja de revisión humana asistida por IA:
  - claim sin validador automático (`sin fuente automatica`) durante la
    ventana V4 — antes quedaba como `sin_dato` sin más trámite;
  - claim contrastado que salga `refutado`;
  - claim que `claim_quality.py` marque de alto riesgo (ver §3) o que
    `value_sensitivity_assessment` marque como sensible en su valoración;
  - los claims ya `verificado` **no** entran a revisión salvo que caigan en
    alguna de las categorías de riesgo anteriores.
  - **Procedencia.** Las marcas cargadas corresponden a control humano asistido
    por IA; no constituyen doble anotacion independiente ni revision humana
    pura.
  - **Sin definir todavía:** qué pasa con el veredicto automático de un claim
    después de revisado. La revisión humana asistida por IA queda guardada como anotación
    aparte (`veredicto_humano`: evidencia / orientación / requiere más fuente
    / no usar / reformular) visible junto al claim; no encontré en el código
    que sobrescriba `verdict` ni que se reste de `verified_claims` o
    `refuted_claims` en los agregados. Si la intención es que la revisión
    humana corrija la tasa de verificabilidad publicada, falta ese cableado
    o falta documentar que es deliberadamente solo un registro paralelo.
- **Control de calidad de claims** (`verificador/claim_quality.py`, nuevo):
  - detecta metacomentarios — el modelo describiendo el propio parser, las
    fuentes o el funcionamiento del verificador en vez de un hecho externo —
    y los saca del contraste automático (verdict forzado a `sin_dato`,
    revisión humana obligatoria);
  - marca claims compuestos parciales para revisión;
  - baja a revisión humana (sin cambiar el verdict) los `verificado` de alto
    riesgo — normas, boletín oficial, datos personales — cuando la fuente no
    alcanza a demostrar el claim completo.

## 2 bis. Decisión 2026-08-18: la revisión humana asistida por IA corrige la tasa publicada

**Decidido**, a mitad de ventana, con nota visible: los veredictos de revision humana asistida por IA
cargados en `data/human_reviews.jsonl` a partir de ahora corrigen el
`veredicto_v2` en la base Postgres (`ia_evidencia`), que es lo que la Serie
V1/V2 ya usaba como capa de recomputo. No se toca el dato duro (texto del
modelo, claim extraído) ni el `verdict` original (V1): se agrega la capa V2
encima, igual que ya hacía el mecanismo existente para la Serie V1.

**Mecanismo usado — ya existía, no se construyó de cero:**
`scripts/human_review_claims.py` + la función Postgres
`iae_apply_human_review()`, que ya tenían este propósito pero apuntaban a un
flujo distinto (CSV + `claim_id` de Postgres). Lo que se agregó hoy fue el
puente entre `data/human_reviews.jsonl` (el formato que usa la bandeja
`/revision-humana` de la app, con `report_id` + `claim_key` +
`veredicto_humano`) y ese mecanismo, matcheando por
`(report_id, model_name, claim_text)` en vez de por `claim_id`, porque
`iae_model_claims` no guarda un indice de posicion.

**Regla de mapeo `veredicto_humano` → `veredicto_v2`:**

| `veredicto_humano` | `veredicto_v2` | motivo |
|---|---|---|
| `evidencia` | `verificado` | el humano confirma que el claim es correcto |
| `no_usar` (metacomentario/no es un claim) | `orientativo` | no es una afirmacion factual, se excluye de verificado/refutado |
| `no_usar` (error factual) | `refutado` | el humano confirma que el dato es incorrecto |
| `reformular` / `requiere_mas_fuente` | `sin_dato` | inconcluso, no se resuelve en ninguna direccion todavia |
| `orientacion` | `orientativo` | no es un claim factual verificable |

**Aplicado hoy:** 143 revisiones de los 6 lotes de esta sesion (report_id
reales de reportes V4, 16-17/08), con resultado neto: 46 `sin_dato →
verificado`, 64 `sin_dato → refutado`, 10 `verificado → refutado` (falsos
positivos corregidos), 10 `verificado → sin_dato`, 3 `sin_dato →
orientativo`, 2 `refutado → verificado`, 1 `refutado → sin_dato`.

**Lo que falta, y por que no se hizo hoy:** `scripts/export_methodology_metrics.py`
es especifico de la Serie V1 (`where r.created_at < '2026-08-04'`) — no
toca V4 y no debia tocarlo. **No existe todavia un export de metricas
equivalente para V4** que muestre `verified_claims_v2` corregido para la
ventana 16-22/08. Construirlo es la pieza que falta para que estas 143
correcciones sean visibles en un numero publicable, no solo consultable via
`scripts/human_review_claims.py status`. Se deja para cuando cierre la
ventana V4, junto con el criterio de deteccion (§3) y la cobertura del IPC
(§6 bis, item 1).

**Nota sobre las 178 revisiones previas al 15/08:** no se tocaron. Sus
`report_id` no matchean contra la tabla `iae_model_claims` actual (68 de
232 intentos de match fallaron antes de filtrar solo la sesion de hoy) —
son de un corpus o momento distinto, fuera de alcance de esta correccion.
Investigar esa discrepancia queda pendiente, sin prioridad asignada.

## 3. Criterio de detención

**Fijado el 2026-08-18, a mitad de ventana, con los datos de revision humana asistida por IA
del dia disponibles.** No es un piloto separado como en V3 (que no aplica
aca: V4 ya tiene revision humana asistida por IA integrada por diseno en cada dia de la
ventana, no en una muestra previa). Se fija con el numero ya visto porque
la revision humana asistida por IA de hoy fue el insumo que lo hizo posible, no al reves —
no se ajusto el umbral para que el numero de hoy quedara comodo; se eligio
antes de saber si el resultado iba a mejorar o empeorar mañana.

**Metrica: tasa de reversion de verdict definitivo.** De los claims que el
sistema clasifico como `verificado` o `refutado` (no `sin_dato`) y que
despues pasaron por revision humana asistida por IA, que proporcion la revision invirtio
(`verificado` que en realidad era `refutado`, o viceversa). No cuenta como
reversion que un `sin_dato` pase a `verificado`/`refutado`: eso es la
revision humana asistida por IA resolviendo una duda que el sistema correctamente no se
animo a resolver solo, no un error del sistema.

Se distingue a proposito de la "precision del extractor" de V3, que medía
si el extractor identificaba bien los claims. Esta mide si el verdict
`verificado`/`refutado` -- lo que efectivamente compone la tasa de
verificabilidad publicada -- es confiable.

**Umbral: 5%.** Si la tasa de reversion de verdict definitivo, acumulada
sobre los claims con verdict definitivo efectivamente revisados, supera el 5%,
la serie V4 queda marcada para auditoria metodologica antes de usar esos
resultados como medicion publica cerrada.

**Estado al fijar el criterio (2026-08-18, primera medicion):** 1 reversion
sobre 53 claims con verdict definitivo revisados = 1,9%. Por debajo del
umbral.

**Recalculado el 2026-08-18 tras el septimo lote (verificacion asistida
por IA):** 3 reversiones sobre 60 claims con verdict definitivo = 5,0%
exacto — en el umbral, no por encima todavia.

**Recalculado de nuevo el 2026-08-18 tras la supervision completa de V4**
(los 235 claims que faltaban, sobre 432 claims con revision humana en
total): **11 reversiones sobre 153 claims con verdict definitivo = 7,19%,
por encima del umbral del 5%.**

**LA REGLA DE DETENCION QUEDA ACTIVADA.** Este documento establece que si
la tasa supera el 5% "la serie V4 se detiene y se investiga la causa antes
de seguir acumulando dias". Con el dato de hoy, esa condicion se cumple.

De las 11 reversiones: 7 son el mismo bug de cruce mensual/interanual ya
identificado y corregido en codigo (commit `0c8dfa1`) — casos con causa
conocida. Las otras 4 (`verificado -> refutado`) son casos nuevos que la
supervision completa encontro: fechas de sancion de leyes citadas mal
(Ley 25.326, Ley 27.699) y un articulo de la LCT equivocado, confirmados
como errores reales por busqueda externa, no fallas del propio
verificador.

**Decision pendiente, explicitamente no resuelta en este documento:** si
detener la serie V4 ahora (dia 3 de 7, con dos dias de datos ya generados
bajo un codigo que en el momento de correr tenia el bug mensual/interanual
activo) o continuar con el motivo de que las causas ya estan identificadas
y en su mayoria corregidas. El criterio se escribio para que activarse
significara algo — evitar la decision porque incomoda seria vaciarlo de
sentido.

Este numero se recalcula cada vez que se cargue un nuevo lote de revision
humana; ver `data/human_reviews.jsonl` y `scripts/human_review_claims.py
status` para el estado corriente.

## 4. Limitaciones específicas de V4, además de las heredadas de §7 del
   preregistro V3

- **Protocolo escrito después de empezar a correr** (ver encabezado). Es la
  limitación más fuerte de esta fase y debe declararse explícitamente si se
  cita en el preprint.
- **Revisor único**, no dos anotadores independientes.
- **Criterio de "alto riesgo" en `claim_quality.py` es una decisión de
  código**, no un umbral acordado y escrito antes de implementarlo. Puede
  underinclude o overinclude categorías sin que quede un registro de por qué
  se trazó ahí la línea.
- **Cambio de extractor a mitad de comparación entre ventanas** (ver §2):
  impide leer V3 vs V4 como una serie continua sin advertirlo.

## 5. Qué no se va a hacer desde ahora (2026-08-18) hasta el cierre del
   2026-08-22

Los primeros dos días de la ventana ya corrieron sin este documento escrito,
así que no puede exigirse retroactivamente. De acá en adelante sí:

- No se agregan modelos, temas ni fuentes durante lo que resta de la
  ventana.
- No se ajustan umbrales, tolerancias ni definiciones de `claim_quality.py`
  una vez fijado este documento.
- No se recorta ni se reetiqueta ningún día por producir un resultado
  inconveniente.

## 6. Registro de desvíos

| fecha | desvío | motivo |
|---|---|---|
| — | — | — |
## 6 bis. Decisiones pendientes al cierre de la ventana (2026-08-22)

Tres decisiones quedaron identificadas durante la revision humana manual
del 2026-08-18 y se difieren deliberadamente hasta el cierre de la
ventana V4, para no tomarlas en caliente sobre datos ya corriendo:

1. **Cobertura de la serie IPC.** `scripts/update_indec_series.py` respeta
   a proposito el inicio ya cargado (2024-01) y no lo extiende hacia
   atras aunque la API de INDEC tiene historia desde 2016. Varios claims
   de 2023 (informalidad, IPC mensual/interanual) salieron `sin_dato` por
   este corte, cuando en algunos casos el dato oficial existe y el claim
   podria haberse verificado o refutado en vez de quedar sin contraste.
   Pendiente: decidir si se amplia el alcance (¿hasta 2023? ¿hasta 2016?)
   y documentar el cambio como corresponde a una decision metodologica,
   no como un fix tecnico.
2. ~~Si la revision humana corrige la tasa de verificabilidad publicada~~
   **Decidido el 2026-08-18: si, corrige.** Ver §2 bis mas abajo.
3. **Criterio de detencion para V4**, equivalente al 0.80 de precision de
   extractor que regia la Serie V3 (§3 de este documento, sin fijar
   todavia).


