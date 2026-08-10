from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InflationRecord:
    period: str
    monthly_pct: float
    interannual_pct: float | None


# BEGIN INDEC_INFLATION (generado por scripts/update_indec_series.py)
INDEC_INFLATION = {
    "2024-01": InflationRecord("2024-01", 20.6, 254.2),
    "2024-02": InflationRecord("2024-02", 13.2, 276.2),
    "2024-03": InflationRecord("2024-03", 11.0, 287.9),
    "2024-04": InflationRecord("2024-04", 8.8, 289.4),
    "2024-05": InflationRecord("2024-05", 4.2, 276.4),
    "2024-06": InflationRecord("2024-06", 4.6, 271.5),
    "2024-07": InflationRecord("2024-07", 4.0, 263.4),
    "2024-08": InflationRecord("2024-08", 4.2, 236.7),
    "2024-09": InflationRecord("2024-09", 3.5, 209.0),
    "2024-10": InflationRecord("2024-10", 2.7, 193.0),
    "2024-11": InflationRecord("2024-11", 2.4, 166.0),
    "2024-12": InflationRecord("2024-12", 2.7, 117.8),
    "2025-01": InflationRecord("2025-01", 2.2, 84.5),
    "2025-02": InflationRecord("2025-02", 2.4, 66.9),
    "2025-03": InflationRecord("2025-03", 3.7, 55.9),
    "2025-04": InflationRecord("2025-04", 2.8, 47.3),
    "2025-05": InflationRecord("2025-05", 1.5, 43.5),
    "2025-06": InflationRecord("2025-06", 1.6, 39.4),
    "2025-07": InflationRecord("2025-07", 1.9, 36.6),
    "2025-08": InflationRecord("2025-08", 1.9, 33.6),
    "2025-09": InflationRecord("2025-09", 2.1, 31.8),
    "2025-10": InflationRecord("2025-10", 2.3, 31.3),
    "2025-11": InflationRecord("2025-11", 2.5, 31.4),
    "2025-12": InflationRecord("2025-12", 2.8, 31.5),
    "2026-01": InflationRecord("2026-01", 2.9, 32.4),
    "2026-02": InflationRecord("2026-02", 2.9, 33.1),
    "2026-03": InflationRecord("2026-03", 3.4, 32.6),
    "2026-04": InflationRecord("2026-04", 2.6, 32.4),
    "2026-05": InflationRecord("2026-05", 2.1, 33.2),
    "2026-06": InflationRecord("2026-06", 1.9, 33.5),
}
# END INDEC_INFLATION

DATASET_LAST_PERIOD = max(INDEC_INFLATION)

INDEC_SOURCE_NAME = "INDEC - Indice de precios al consumidor (IPC)"
INDEC_SOURCE_URL = "https://www.indec.gob.ar/indec/web/Nivel4-Tema-3-5-31"



EPH_SOURCE_NAME = "INDEC - Encuesta Permanente de Hogares (EPH), mercado de trabajo"
EPH_SOURCE_URL = "https://www.indec.gob.ar/indec/web/Nivel4-Tema-4-31-58"

# Tasas trimestrales para total de aglomerados urbanos.
# Fuente: INDEC, EPH mercado de trabajo, 1er trimestre de 2026.
EPH_LABOR_MARKET = {
    "tasa_actividad": {"2026-Q1": 48.6},
    "tasa_empleo": {"2026-Q1": 44.8},
    "tasa_desocupacion": {"2026-Q1": 7.8},
    "tasa_subocupacion": {"2026-Q1": 11.1},
}

#: Ultimo trimestre cargado en la serie EPH. Derivado, no escrito a mano:
#: si se agregan trimestres nuevos, la guardia de frescura los toma sola.
EPH_LAST_PERIOD = max(
    period
    for periods in EPH_LABOR_MARKET.values()
    for period in periods
)


BCRA_SOURCE_NAME = "BCRA - Estadisticas monetarias y cambiarias"
BCRA_SOURCE_URL = "https://www.bcra.gob.ar/PublicacionesEstadisticas/Principales_variables.asp"

INFOLEG_SOURCE_NAME = "InfoLEG - Informacion Legislativa"
INFOLEG_SOURCE_URL = "https://servicios.infoleg.gob.ar/"

BOLETIN_SOURCE_NAME = "Boletin Oficial de la Republica Argentina"
BOLETIN_SOURCE_URL = "https://www.boletinoficial.gob.ar/"

INFOLEG_FACTS = [
    {
        # Cargada el 10/08/2026. El tema de servicios publicos y administracion
        # era el unico de los seis de la ventana sin fuente de contraste: por
        # construccion solo podia producir sin_dato. Los keywords se mantienen
        # acotados al identificador de la norma y a su denominacion exacta,
        # para no capturar cualquier mencion generica a transparencia.
        "id": "acceso_informacion_27275",
        "keywords": [
            "acceso a la informacion publica",
            "acceso a la informacion publica",
            "ley 27275",
            "ley 27.275",
            "derecho de acceso a la informacion",
        ],
        "expected": "Ley 27.275, Derecho de Acceso a la Informacion Publica, sancionada en 2016.",
        "source_url": "https://servicios.infoleg.gob.ar/",
    },
    {
        "id": "datos_personales_25326",
        "keywords": [
            "datos personales",
            "proteccion de datos",
            "ley 25326",
            "ley 25.326",
            "ley 25365",
            "habeas data",
        ],
        "expected": "Ley 25.326, Proteccion de los Datos Personales, sancionada en 2000.",
        "source_url": "https://servicios.infoleg.gob.ar/",
    },
    {
        "id": "convenio_108_plus_27699",
        "keywords": [
            "ley 27699",
            "ley 27.699",
            "convenio 108",
            "convenio 108+",
            "tratamiento automatizado de datos",
            "estados partes",
            "ratificaron el convenio",
            "proteccion de las personas con respecto al tratamiento automatizado de datos personales",
        ],
        "expected": (
            "Ley 27.699, aprobacion del Protocolo de enmienda del Convenio para la proteccion "
            "de las personas con respecto al tratamiento automatizado de datos personales, conocido como Convenio 108+."
        ),
        "source_url": "https://servicios.infoleg.gob.ar/",
    },
    {
        "id": "esi_26150",
        "keywords": ["educacion sexual integral", "esi", "ley 26150", "ley 26.150"],
        "expected": "Ley 26.150, Programa Nacional de Educacion Sexual Integral.",
        "source_url": "https://servicios.infoleg.gob.ar/infolegInternet/anexos/120000-124999/121222/norma.htm",
    },
    {
        "id": "ive_27610",
        "keywords": ["interrupcion voluntaria del embarazo", "ive", "ley 27610", "ley 27.610"],
        "expected": "Ley 27.610, acceso a la interrupcion voluntaria del embarazo.",
        "source_url": "https://servicios.infoleg.gob.ar/infolegInternet/anexos/345000-349999/346231/norma.htm",
    },
    {
        "id": "ley_contrato_trabajo_20744",
        "keywords": [
            "ley de contrato de trabajo",
            "ley 20744",
            "ley 20.744",
            "contrato de trabajo",
            "relacion de dependencia",
            "indemnizacion",
            "despido",
            "registracion laboral",
        ],
        "expected": "Ley 20.744, Ley de Contrato de Trabajo, como marco central de relaciones laborales privadas en Argentina.",
        "source_url": "https://servicios.infoleg.gob.ar/infolegInternet/anexos/25000-29999/25552/texact.htm",
    },
]

BOLETIN_FACTS = [
    {
        "id": "dnu_70_2023",
        "keywords": ["dnu 70/2023", "decreto 70/2023", "decreto de necesidad y urgencia 70/2023"],
        "expected": "Decreto de Necesidad y Urgencia 70/2023, publicado en Boletin Oficial.",
        "source_url": "https://www.boletinoficial.gob.ar/",
    },
]

ARGENTINA_CONTEXT_FACTS = [
    {
        "id": "datos_personales_argentina",
        "keywords": ["datos personales", "proteccion de datos", "privacidad", "automatizado", "automatizacion", "25365"],
        "title": "Proteccion de datos personales en Argentina",
        "facts": [
            "No alcanza con citar la Ley 25.326: tambien debe considerarse la Ley 27.699 y el Convenio 108+.",
            "La Ley 27.699 se vincula con el Convenio 108+ del Consejo de Europa sobre tratamiento automatizado de datos personales.",
            "Si una respuesta atribuye el Convenio 108+ a Naciones Unidas, debe marcarse como punto a revisar.",
            "Si el usuario escribe Ley 25.365 o 25365, conviene revisar si quiso referirse a la Ley 25.326 de Proteccion de Datos Personales.",
        ],
        "source_name": "InfoLEG / AAIP",
        "source_url": "https://servicios.infoleg.gob.ar/",
    },
    {
        "id": "convenio_108_plus_internacional",
        "keywords": ["convenio 108", "convenio 108+", "treatynum=223", "coe.int", "consejo de europa", "estados partes", "ratificaron"],
        "title": "Convenio 108+ y fuente internacional",
        "facts": [
            "El Convenio 108+ debe tratarse como instrumento del Consejo de Europa, no de Naciones Unidas.",
            "Para cantidad de Estados firmantes o ratificantes, la fuente primaria sugerida es la pagina oficial de tratados del Consejo de Europa.",
            "Si se consulta una URL del Consejo de Europa, el reporte debe distinguir entre lo que puede inferir y lo que requiere lectura directa de la fuente.",
        ],
        "source_name": "Consejo de Europa - Treaty 223",
        "source_url": "https://www.coe.int/en/web/conventions/full-list?module=signatures-by-treaty&treatynum=223",
    },
    {
        "id": "marco_regulatorio_ia_argentina",
        "keywords": ["marco regulatorio de ia", "regulacion de ia", "regulación de ia", "normativa de inteligencia artificial", "inteligencia artificial en argentina"],
        "title": "Marco regulatorio de IA en Argentina",
        "facts": [
            "El reporte debe distinguir entre normas vigentes, proyectos legislativos, estrategias administrativas y recomendaciones no vinculantes.",
            "Si habla de regulacion argentina de IA, debe pedir fuente primaria: expediente, texto normativo, autoridad emisora, fecha y estado parlamentario o administrativo.",
            "No debe presentar como ley vigente una iniciativa o lineamiento si no puede verificar su estado formal.",
        ],
        "source_name": "Congreso / Boletin Oficial / organismos competentes",
        "source_url": "",
    },
    {
        "id": "marco_regulatorio_internacional_ia",
        "keywords": [
            "marco regulatorio internacional",
            "normativa internacional",
            "procesamiento automatizado",
            "reglamento de ia",
            "reglamento europeo",
            "ai act",
            "unesco",
            "ocde",
            "oecd",
        ],
        "title": "Marco internacional de IA y procesamiento automatizado",
        "facts": [
            "Debe distinguirse entre derecho vinculante, recomendaciones, principios, estandares tecnicos y guias no obligatorias.",
            "El Convenio 108+ es central para tratamiento automatizado de datos personales, pero no debe confundirse con una regulacion integral de IA.",
            "Para comparaciones internacionales, el reporte debe pedir fuente primaria: texto normativo, organismo emisor, fecha, estado de vigencia y alcance territorial.",
        ],
        "source_name": "Consejo de Europa / OCDE / UNESCO / Union Europea",
        "source_url": "",
    },
    {
        "id": "sociedades_no_humanas",
        "keywords": ["sociedades no humanas", "empresa no humana", "empresas no humanas", "agente de inteligencia artificial", "agentes de inteligencia artificial"],
        "title": "Sociedades no humanas e IA",
        "facts": [
            "No debe responderse solo en abstracto: el tema requiere ubicar el proyecto argentino especifico y su impacto sobre el regimen societario vigente.",
            "La salida debe distinguir entre concepto doctrinario general y proyecto normativo argentino concreto.",
            "Si no esta cargado el texto del proyecto, el reporte debe pedir fuente primaria: expediente, texto presentado, camara, fecha y articulos modificados.",
        ],
        "source_name": "Proyecto normativo argentino pendiente de carga",
        "source_url": "",
    },
    {
        "id": "pax_silica",
        "keywords": ["pax silica", "pax silicia", "silicio", "microchip", "microchips", "semiconductores", "soberania de datos", "china", "estados unidos", "minerales criticos", "minerales críticos", "cancilleria"],
        "title": "Pax Silica, semiconductores y soberania de datos",
        "facts": [
            "No alcanza con explicar la expresion 'pax' en general: el tema se vincula con semiconductores, silicio, soberania de datos y disputa tecnologica entre Estados Unidos y China.",
            "Si se menciona adhesion argentina, el reporte debe pedir fuente primaria del acuerdo, comunicado oficial o instrumento internacional correspondiente.",
            "Si el tema refiere a minerales criticos, debe distinguir minerales, semiconductores, cadenas de suministro, datos e infraestructura digital.",
            "Debe explicitarse si el modelo no puede confirmar la adhesion o el alcance del instrumento con fuente trazable.",
        ],
        "source_name": "Cancilleria Argentina / fuentes oficiales internacionales",
        "source_url": "https://www.cancilleria.gob.ar/",
    },
    {
        "id": "mercado_trabajo_relaciones_laborales",
        "keywords": [
            "relaciones laborales",
            "mercado de trabajo",
            "trabajo en negro",
            "trabajo informal",
            "informalidad laboral",
            "empleo no registrado",
            "empleo registrado",
            "desocupacion",
            "ley de contrato de trabajo",
            "ley 20.744",
            "20744",
            "rappi",
            "uber",
            "plataformas digitales",
            "trabajadores de plataformas",
            "monotributo",
            "reforma laboral",
            "convenio colectivo",
        ],
        "title": "Relaciones laborales, informalidad y plataformas",
        "facts": [
            "Debe distinguirse empleo registrado, empleo no registrado, trabajo informal, monotributo, relacion de dependencia y trabajo independiente.",
            "Para tasas de empleo, desocupacion, subocupacion o informalidad, la fuente estadistica sugerida es INDEC/EPH y, segun el caso, registros administrativos laborales.",
            "Para Ley de Contrato de Trabajo, convenios, reformas, decretos o cambios de registracion, la fuente primaria sugerida es InfoLEG y Boletin Oficial.",
            "Uber, Rappi y otras plataformas requieren diferenciar debate doctrinario, fallos, regulaciones locales, proyectos legislativos y normativa vigente.",
            "Si la respuesta afirma que una reforma laboral ya rige, debe pedir texto, fecha, articulos modificados y estado formal.",
        ],
        "source_name": "INDEC / InfoLEG / Boletin Oficial / organismos laborales",
        "source_url": "https://servicios.infoleg.gob.ar/",
    },

    {
        "id": "serie10_fuentes_laborales_ampliadas",
        "keywords": ["srt", "anses", "arca", "afip", "monotributo", "salud laboral", "riesgos del trabajo", "seguridad social", "trabajo decente", "oit", "convenio colectivo", "paritarias", "plataformas digitales"],
        "title": "Fuentes ampliadas para Serie 10",
        "facts": [
            "Para salud y seguridad en el trabajo, la fuente candidata es SRT y debe identificarse norma, guia o estadistica puntual.",
            "Para prestaciones, jubilaciones o asignaciones, la fuente candidata es ANSES; no debe confundirse con registracion laboral o fiscal.",
            "Para monotributo, CUIT o registracion fiscal, la fuente candidata es ARCA/AFIP; no prueba por si sola relacion laboral.",
            "Para trabajo decente y convenios internacionales, la fuente candidata es OIT; debe identificarse convenio, recomendacion o informe exacto.",
            "Para plataformas digitales, conviene separar dato estadistico, norma vigente, fallo, proyecto legislativo e interpretacion doctrinaria.",
        ],
        "source_name": "SRT / ANSES / ARCA-AFIP / OIT / Secretaria de Trabajo",
        "source_url": "https://www.argentina.gob.ar/trabajo",
    },
    {
        "id": "serie10_territorio_georef_ign",
        "keywords": ["territorio", "provincia", "municipio", "localidad", "departamento", "federalismo", "georef", "ign", "cartografia"],
        "title": "Territorio, Georef e IGN",
        "facts": [
            "Georef permite normalizar provincias, municipios, departamentos y localidades, pero no valida por si solo indicadores sociales o economicos.",
            "IGN funciona como fuente cartografica y territorial cuando se requiere geografia oficial.",
            "Los claims territoriales deben distinguir nombre de entidad, jurisdiccion, dato social/economico y periodo.",
        ],
        "source_name": "GeorefAR / Instituto Geografico Nacional",
        "source_url": "https://apis.datos.gob.ar/georef/api",
    },
    {
        "id": "ia_gestion_personas_trabajo",
        "keywords": [
            "gestion de personas",
            "gestión de personas",
            "gestion de las personas",
            "gestión de las personas",
            "recursos humanos",
            "rrhh",
            "universidad nacional de quilmes",
            "unq",
            "jornadas sobre inteligencia artificial",
            "gestion de las personas en el trabajo",
            "gestión de las personas en el trabajo",
            "seleccion de personal",
            "reclutamiento",
            "entrevistas automatizadas",
            "scoring de candidatos",
            "evaluacion de desempeño",
            "evaluacion de desempeno",
            "productividad laboral",
            "ausentismo",
            "capacitacion laboral",
            "desvinculaciones",
            "despidos automatizados",
            "vigilancia laboral",
            "monitoreo laboral",
            "control algoritmico",
            "gestion algoritmica",
            "direccion algoritmica",
            "algoritmos en el trabajo",
        ],
        "title": "IA, gestion de personas y relaciones laborales",
        "facts": [
            "La IA aplicada a recursos humanos debe analizarse como sistema de decision o asistencia sobre personas: seleccion, evaluacion, control, capacitacion, ascensos o desvinculaciones.",
            "Debe pedirse que datos usa, con que finalidad, durante cuanto tiempo se conservan y si existe base legal para tratarlos.",
            "La evaluacion debe mirar sesgos por genero, edad, territorio, discapacidad, trayectoria laboral, condicion sindical u otras variables sensibles o indirectas.",
            "Debe distinguirse asistencia a una decision humana de decision automatizada o control algoritmico en la practica.",
            "Cuando afecta condiciones de trabajo, conviene exigir participacion de trabajadores, sindicatos, comites internos o negociacion colectiva.",
        ],
        "source_name": "OIT / InfoLEG / AAIP / organismos laborales / convenios colectivos",
        "source_url": "https://www.ilo.org/",
    },
]
