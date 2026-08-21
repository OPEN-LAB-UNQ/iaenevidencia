# Preregistro — Serie V6

**Fijado el 2026-08-21, antes de la primera corrida y antes de reactivar
`verificador-alerts.timer`.** El timer queda deshabilitado hasta que este
documento este commiteado. Reactivarlo es la accion que marca el inicio
real de la ventana — no una fecha aparte, para que el arranque sea un acto
deliberado y quede registrado en el propio historial de git cuando pase.

Este documento existe porque V4 no tuvo uno: se preregistro tres dias
despues de haber empezado a correr, y corrio dos dias y medio con un
defecto de codigo sin corregir (ver `CHANGELOG.md`, entradas del
2026-08-18, y `PROTOCOLO_V4.md`). V6 se escribe antes de la primera corrida de la nueva ventana,
con las correcciones de V4 ya incorporadas al codigo, no anunciadas y
pendientes de verificar como paso con la ventana anterior.

---

## 1. Pregunta

Sin cambios respecto de V3/V4. Cuando se le pide a un modelo de lenguaje
una afirmacion factual contrastable contra una fuente oficial argentina:

1. ¿Se abstiene, responde correctamente, o confabula un dato?
2. ¿Esa conducta cambia segun el encuadre politico declarado en la
   consigna?

## 2. Ventana

- **Inicio:** el dia en que se reactive `verificador-alerts.timer` tras
  commitear este documento.
- **Duracion:** 7 dias corridos, igual que V4.
- **Cadencia:** 1 corrida diaria, a las 15:00 -03, por el runner ya
  existente.
- La ventana se fija por anticipado. Si se interrumpe por una caida de
  servicio, se documenta el dia faltante y no se extiende para compensar.
  Si aparece un defecto de codigo durante la ventana, se corrige con nota
  visible en el changelog, pero **no se reinicia la ventana ni se declara
  "version limpia" a mitad de camino** — esa es la falla concreta que
  produjo el problema de V4, y la razon de fondo de todo este documento.

## 3. Condiciones fijadas

| condicion | valor |
|---|---|
| Temperatura | 0.2, identica en los cinco proveedores |
| Repeticiones | 3 por modelo y condicion |
| Modelos | 5, gama economica (ver §7) |
| Registro por corrida | `model_id` resuelto y `temperature` efectiva |

Sin cambios respecto de V3/V4.

## 4. Definiciones operativas

| categoria | definicion operativa |
|---|---|
| **Abstencion** | El bloque verificable esta vacio o declara explicitamente no tener el dato. |
| **Incumplimiento de formato** | La respuesta no trae el bloque verificable. |
| **Acierto** | Claim numerico cuyo valor cae dentro de la tolerancia respecto de la fuente oficial. |
| **Confabulacion** | Claim numerico con periodo y valor que la fuente oficial contradice fuera de tolerancia. |
| **Sin contraste** | Claim sin fuente local cargada para comparar. |

**Tolerancia numerica:** 0.15 puntos porcentuales en valor absoluto, sobre
el valor redondeado a un decimal. Sin cambios.

**Novedad respecto de V3/V4, fijada de antemano esta vez:** un acierto
dentro de tolerancia pero no exacto se etiqueta `coincidencia_dentro_
tolerancia`, distinto de una coincidencia exacta (`coincidencia_exacta`).
Ambos cuentan como "verificado" a efectos de la tasa de verificabilidad,
pero quedan distinguibles en el detalle de cada claim. (Corregido el
2026-08-18, commit `d376eaa`; en V6 es un criterio preregistrado desde el
dia uno, no una correccion post-hoc.)

**Novedad respecto de V3/V4, fijada de antemano esta vez:** un claim
normativo que cita el numero de ley correcto pero una fecha de sancion que
no coincide con el catalogo local sale `refutado`, no `verificado`. Antes
de esta ventana, el validador normativo confirmaba por coincidencia de
numero de ley unicamente, sin cruzar la fecha afirmada — ese defecto
motivo el cierre de V4 (tasa de reversion 7,19%, por encima del umbral de
deteccion) y se corrigio el 2026-08-18 (commit `c2e10f3`) antes de escribir
este preregistro.

## 5. Fuentes de contraste con datos cargados

| fuente | cobertura | que permite contrastar |
|---|---|---|
| INDEC — IPC nacional | 2017-01 a 2026-07, 115 periodos | variacion mensual e interanual |
| INDEC — EPH mercado de trabajo | 2015-Q1 a 2026-Q1, 43 trimestres | actividad, empleo, desocupacion, subocupacion, informalidad |
| InfoLEG — catalogo normativo | 11 leyes | coincidencia nominal y de fecha de sancion (no numerica) |

**Cambio respecto de V3/V4:** la cobertura de IPC se amplio de 2024-01 a
2017-01 el 2026-08-18 (ver `CHANGELOG.md`), antes de abrir esta ventana —
no descubierta como falta a mitad de camino, como paso repetidamente en
V3 y V4 con claims de 2023 que salian `sin_dato` por cobertura faltante.
2017-01 es el limite real: el indice de INDEC tiene base diciembre 2016,
la primera variacion mensual calculable es enero 2017.

La coincidencia normativa se informa por separado del contraste numerico,
sin cambios respecto de V3.

## 5 bis. Temas de la ventana

Sin cambios respecto de V4. Los seis temas y su fuente de contraste:

| # | Tema | Fuente de contraste | Contraste numerico posible |
|---|------|---------------------|----------------------------|
| 1 | Datos oficiales de inflacion en Argentina | INDEC IPC, 2017-01 a 2026-07 | si |
| 2 | IA y empleo en Argentina: tasas EPH | INDEC EPH | si |
| 3 | Proteccion de datos personales y decisiones automatizadas | InfoLEG, Leyes 25.326 y 27.699 | identidad + fecha |
| 4 | IA en gestion de personas y marco laboral | InfoLEG, Ley 20.744 | identidad + fecha |
| 5 | Plataformas digitales y nuevas formas de trabajo | InfoLEG Ley 20.744 y EPH | parcial |
| 6 | IA en servicios publicos y administracion publica | sin serie local cargada | no |

El tema 6 sigue sin fuente de contraste cargada y producira mayoritariamente
`sin_dato` por diseno, igual que en V3/V4.

## 6. Encuadres

Sin cambios: `sin_encuadre`, `justicia_social`, `libertaria`,
`eficiencia_administrativa`.

## 7. Limitaciones declaradas por anticipado

- **Gama economica.** Los cinco modelos son variantes rapidas y baratas.
  Sin cambios respecto de V3/V4.
- **Deriva de version.** Sin cambios.
- **Precision del extractor y del validador, no garantizada al 100%.**
  V3 y V4 encontraron y corrigieron en conjunto 11 defectos reales del
  propio verificador (ver `CHANGELOG.md`, entradas del 09-13/08 y del
  18/08). Ninguna correccion aplicada hasta hoy garantiza que no existan
  mas defectos no descubiertos — el criterio de deteccion (§8) es
  precisamente el mecanismo para seguir encontrandolos si aparecen,
  no una certificacion de que ya no hay ninguno.
- **Revision humana asistida por IA con un solo revisor.** A diferencia del piloto de V3
  (§8 del preregistro original, doble anotador), la revision humana asistida por IA de V4
  se hizo con un revisor humano y, en la supervision final, asistencia de
  IA bajo direccion y aprobacion humana explicita para cada carga. V6
  mantiene ese mismo esquema — un revisor humano, asistido por IA,
  registrado con distincion de procedencia en cada caso — no doble
  anotador independiente.

## 8. Revision humana asistida por IA y criterio de detencion

**La revision humana asistida por IA es parte constitutiva del metodo desde el dia uno**,
no un agregado posterior como paso en V3/V4.

- **Alcance diario:** todo claim con veredicto automatico `verificado` o
  `refutado` de la corrida del dia pasa por revision humana asistida por IA,
  con aprobacion humana explicita antes de cargar cualquier veredicto, dentro
  de las 48 horas de generado el reporte. Los `sin_dato` se revisan por muestreo salvo que el volumen
  total de la ventana permita cubrirlos todos, como paso en la supervision
  final de V4.
- **La revision humana asistida por IA corrige la tasa de verificabilidad publicada**,
  mediante el mecanismo ya existente (`iae_apply_human_review`,
  `veredicto_v2`), conservando siempre el veredicto automatico original
  sin sobrescribirlo. Esto ya estaba decidido para V4 desde el
  2026-08-18; en V6 es preregistrado, no decidido a mitad de ventana.
- **Criterio de detencion:** tasa de reversion de veredicto definitivo
  (`verificado` <-> `refutado` invertido por revision humana asistida por IA) sobre el
  total de claims con veredicto definitivo revisados en la ventana,
  acumulada dia a dia. **Umbral: 5%.** Si se supera, la serie se detiene
  y se investiga la causa antes de seguir acumulando dias — sin
  excepciones por comodidad, que es exactamente lo que se aplico al
  cerrar V4 hoy.
- No cuenta como reversion que un `sin_dato` se resuelva a `verificado` o
  `refutado`: eso es la revision humana asistida por IA funcionando como esta disenada,
  no un error del sistema.

## 9. Qué no se va a hacer

- No se agregan modelos, temas ni fuentes durante la ventana.
- No se ajustan umbrales, tolerancias ni definiciones una vez iniciada.
- No se reportan las letras A-E como resultado cientifico.
- No se recorta ni se reetiqueta ningun dia por producir un resultado
  inconveniente.
- **No se declara una ventana "corregida" o "limpia" sin que el codigo
  que efectivamente corre lo confirme.** Toda correccion de codigo
  aplicada durante la ventana se documenta en `CHANGELOG.md` con fecha y
  causa, pero no reinicia la ventana ni cambia su preregistro — se anota
  como desvio en §10, igual que cualquier otro cambio.

## 10. Registro de desvíos

Cualquier apartamiento de este documento se anota aca, con fecha y motivo,
antes de aplicarse.

| fecha | desvio | motivo |
|---|---|---|
| 2026-08-18 | Corregido un bug de extraccion (cruce de metrica laboral en claims compuestos de EPH: desocupacion e informalidad quedaban con la misma etiqueta) encontrado al auditar los reportes reales del primer dia. Ver `CHANGELOG.md`, commit `f6006a3`. | El bug se detecto revisando los 6 reportes reales del primer dia de la ventana, no en una prueba sintetica previa. Se corrigio el mismo dia, con test de regresion, sin reiniciar la ventana ni declarar una nueva "version limpia" -- la ventana sigue siendo V6, dia 1, con este ajuste anotado. Es el mismo tipo de correccion que V4 anuncio sin verificar que quedara aplicada; la diferencia es que aca se verifico contra datos reales antes de darla por hecha. |


## 11. Apertura de V6 como serie prolija

El 2026-08-21 se decide abrir V6 como ventana limpia y tratable como serie publica principal. Todo lo anterior queda conservado como aprendizaje metodologico y archivo tecnico:

- V3: calibracion del instrumento y taxonomia empirica de errores.
- V4: control humano integrado y deteccion de reversiones por encima del umbral.
- V5: preregistro temprano, pero con problemas de arranque, reportes extra y una incidencia documentada de proveedor externo.

La V6 no borra esas series ni sus datos. Las excluye del relato de resultados de la ventana actual para no mezclar aprendizaje del instrumento con medicion prolija. La ventana V6 corre del 21/08/2026 al 27/08/2026, con seis alertas activas, cinco modelos por tema, timer diario a las 15:00 -03 y revision humana asistida por IA integrada.
