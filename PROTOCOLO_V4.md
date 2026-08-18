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
- **Capa de revisión humana.** Cola de claims marcados
  `requires_human_review` (bandeja en `/revision-humana`, persistida en
  `data/human_reviews.jsonl`). Se marca para revisión humana:
  - todo claim sin validador automático (`sin fuente automatica`) durante la
    ventana V4 — antes quedaba como `sin_dato` sin más trámite;
  - todo claim contrastado que salga `refutado`;
  - todo claim que `claim_quality.py` marque de alto riesgo (ver §3) o que
    `value_sensitivity_assessment` marque como sensible en su valoración;
  - los claims ya `verificado` **no** entran a revisión salvo que caigan en
    alguna de las categorías de riesgo anteriores.
  - **Un solo revisor** (`reviewer` queda fijo como "Maximiliano" en el
    código, `verificador/web.py:7557`), sin segundo anotador. Distinto del
    esquema de doble anotador que pedía §8 del preregistro V3.
  - **Sin definir todavía:** qué pasa con el veredicto automático de un claim
    después de revisado. La revisión humana queda guardada como anotación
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

## 3. Criterio de detención

**Sin fijar todavía.** El preregistro V3 (§8) paraba la serie si la precisión
del extractor bajaba de 0.80, medida contra una muestra anotada a mano del
piloto. Para V4 no hay una muestra anotada equivalente ni un número de
referencia. Hasta que se defina y se mida, ningún resultado de V4 debería
citarse como más confiable que "medición corta bajo protocolo revisado
sobre la marcha".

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
2. **Si la revision humana corrige la tasa de verificabilidad publicada**
   o queda como anotacion paralela (ver §2 de este documento).
3. **Criterio de detencion para V4**, equivalente al 0.80 de precision de
   extractor que regia la Serie V3 (§3 de este documento, sin fijar
   todavia).


