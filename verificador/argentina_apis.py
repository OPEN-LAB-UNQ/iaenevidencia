from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ArgentinaApiSource:
    id: str
    name: str
    agency: str
    base_url: str
    docs_url: str
    domains: tuple[str, ...]
    keywords: tuple[str, ...]
    status: str
    integration: str
    use_for: str
    caveat: str


ARGENTINA_API_SOURCES: tuple[ArgentinaApiSource, ...] = (
    ArgentinaApiSource(
        id="datos_argentina_series",
        name="API de Series de Tiempo",
        agency="Datos Argentina",
        base_url="https://apis.datos.gob.ar/series/api",
        docs_url="https://series-tiempo.argentina.apidocs.ar/",
        domains=("economia", "trabajo", "poblacion", "energia", "series historicas"),
        keywords=("series", "datos argentina", "api series", "inflacion", "ipc", "desempleo", "empleo", "pbi", "canasta"),
        status="api_disponible",
        integration="preparada",
        use_for="Indicadores con evolucion cronologica publicados por organismos nacionales.",
        caveat="Requiere mapear cada indicador a su serie_id antes de verificar claims numericos.",
    ),
    ArgentinaApiSource(
        id="bcra_principales_variables",
        name="Principales variables monetarias y financieras",
        agency="Banco Central de la Republica Argentina",
        base_url="https://api.bcra.gob.ar",
        docs_url="https://www.bcra.gob.ar/catalogo_de_datos/principales-variables-monetarias-y-financieras/",
        domains=("tipo de cambio", "tasas", "reservas", "base monetaria", "depositos", "prestamos"),
        keywords=("bcra", "banco central", "tipo de cambio", "dolar", "reservas", "tasa", "base monetaria"),
        status="api_disponible",
        integration="preparada",
        use_for="Variables monetarias, financieras y cambiarias con cobertura temporal.",
        caveat="No debe mezclarse dolar oficial, mayorista, minorista, financieros o series de distinta frecuencia.",
    ),
    ArgentinaApiSource(
        id="datos_argentina_catalogo",
        name="Portal Nacional de Datos Publicos",
        agency="Datos Argentina",
        base_url="https://datos.gob.ar",
        docs_url="https://www.argentina.gob.ar/datos-abiertos",
        domains=("catalogo", "datasets", "organismos", "datos publicos"),
        keywords=("datos abiertos", "datos argentina", "dataset", "catalogo", "api", "fuente de datos"),
        status="catalogo_disponible",
        integration="preparada",
        use_for="Descubrir datasets oficiales y registrar metadatos de origen.",
        caveat="No todos los datasets tienen API; algunos requieren descarga CSV/XLSX o scraping documental.",
    ),
    ArgentinaApiSource(
        id="georef_ar",
        name="GeorefAR - Servicio de Normalizacion de Datos Geograficos",
        agency="Datos Argentina / GeorefAR",
        base_url="https://apis.datos.gob.ar/georef/api",
        docs_url="https://datosgobar.github.io/georef-ar-api/",
        domains=("provincias", "municipios", "localidades", "departamentos", "geografia"),
        keywords=("provincia", "municipio", "localidad", "departamento", "georef", "territorio", "federal"),
        status="api_disponible",
        integration="preparada",
        use_for="Normalizar nombres geograficos y fortalecer lectura territorial.",
        caveat="Sirve para entidad geografica, no para validar por si sola datos sociales o economicos.",
    ),
    ArgentinaApiSource(
        id="infoleg_normativa",
        name="InfoLEG",
        agency="Ministerio de Justicia / Informacion Legislativa",
        base_url="https://servicios.infoleg.gob.ar/infolegInternet/buscar.do",
        docs_url="https://servicios.infoleg.gob.ar/infolegInternet/buscar.do",
        domains=("leyes", "decretos", "normativa", "vigencia", "texto ordenado"),
        keywords=("infoleg", "ley", "decreto", "norma", "vigencia", "contrato de trabajo", "datos personales", "esi", "ive"),
        status="fuente_web_oficial",
        integration="parcial",
        use_for="Contrastar existencia, numero, texto y vigencia de normas nacionales.",
        caveat="El MVP usa catalogo local y enlaces; la automatizacion completa requiere parser normativo robusto.",
    ),
    ArgentinaApiSource(
        id="boletin_oficial",
        name="Boletin Oficial",
        agency="Boletin Oficial de la Republica Argentina",
        base_url="https://www.boletinoficial.gob.ar",
        docs_url="https://www.boletinoficial.gob.ar/",
        domains=("decretos", "resoluciones", "actos administrativos", "publicaciones oficiales"),
        keywords=("boletin oficial", "dnu", "decreto", "resolucion", "disposicion", "publicado"),
        status="fuente_web_oficial",
        integration="parcial",
        use_for="Verificar publicacion formal de actos administrativos y normas recientes.",
        caveat="Para verificacion automatica fina hace falta identificar seccion, fecha, numero y texto publicado.",
    ),
    ArgentinaApiSource(
        id="aaip_datos_personales",
        name="AAIP y marco de datos personales",
        agency="Agencia de Acceso a la Informacion Publica",
        base_url="https://www.argentina.gob.ar/aaip",
        docs_url="https://www.argentina.gob.ar/aaip",
        domains=("datos personales", "privacidad", "ley 25326", "convenio 108+", "derechos arca"),
        keywords=("aaip", "datos personales", "privacidad", "ley 25.326", "ley 27.699", "convenio 108"),
        status="fuente_web_oficial",
        integration="contextual",
        use_for="Evaluar claims y omisiones sobre proteccion de datos personales.",
        caveat="Debe distinguir ley vigente, criterios administrativos, dictamen, guia y recomendacion.",
    ),
    ArgentinaApiSource(
        id="indec_eph_laboral",
        name="INDEC / EPH y mercado de trabajo",
        agency="INDEC",
        base_url="https://www.indec.gob.ar",
        docs_url="https://www.indec.gob.ar/indec/web/Nivel3-Tema-4",
        domains=("empleo", "desocupacion", "subocupacion", "informalidad", "mercado de trabajo"),
        keywords=("eph", "mercado de trabajo", "desocupacion", "subocupacion", "informalidad", "empleo", "trabajo en negro"),
        status="fuente_estadistica",
        integration="preparada",
        use_for="Contrastar indicadores laborales y contexto socioeconomico.",
        caveat="Hay que cuidar periodo, aglomerado, tasa, poblacion de referencia y frecuencia.",
    ),
    ArgentinaApiSource(
        id="srt_riesgos_trabajo",
        name="SRT - Salud y seguridad en el trabajo",
        agency="Superintendencia de Riesgos del Trabajo",
        base_url="https://www.argentina.gob.ar/srt",
        docs_url="https://www.argentina.gob.ar/srt",
        domains=("salud laboral", "riesgos del trabajo", "accidentes", "enfermedades profesionales"),
        keywords=("srt", "riesgos del trabajo", "salud laboral", "seguridad e higiene", "accidente laboral", "enfermedad profesional"),
        status="fuente_web_oficial",
        integration="contextual",
        use_for="Derivar claims sobre salud laboral, riesgos del trabajo, accidentes y normativa preventiva.",
        caveat="Requiere identificar norma, estadistica o guia puntual antes de marcar verificado/refutado.",
    ),
    ArgentinaApiSource(
        id="trabajo_relaciones_laborales",
        name="Relaciones laborales y empleo",
        agency="Secretaria de Trabajo, Empleo y Seguridad Social",
        base_url="https://www.argentina.gob.ar/trabajo",
        docs_url="https://www.argentina.gob.ar/trabajo",
        domains=("empleo", "registracion", "convenios", "paritarias", "plataformas"),
        keywords=("ministerio de trabajo", "secretaria de trabajo", "empleo registrado", "empleo no registrado", "convenio colectivo", "paritarias", "plataformas digitales"),
        status="fuente_web_oficial",
        integration="contextual",
        use_for="Derivar claims laborales que requieren fuente normativa, estadistica o administrativa.",
        caveat="Debe separarse dato estadistico, norma vigente, convenio, fallo, proyecto o interpretacion doctrinaria.",
    ),
    ArgentinaApiSource(
        id="anses_seguridad_social",
        name="Prestaciones y seguridad social",
        agency="ANSES",
        base_url="https://www.anses.gob.ar/",
        docs_url="https://www.anses.gob.ar/",
        domains=("jubilaciones", "pensiones", "asignaciones", "seguridad social"),
        keywords=("anses", "jubilacion", "jubilaciones", "pension", "auh", "asignacion universal", "seguridad social"),
        status="fuente_web_oficial",
        integration="contextual",
        use_for="Derivar claims sobre prestaciones, cobertura y seguridad social.",
        caveat="Requiere norma, prestacion o serie puntual para validacion automatica.",
    ),
    ArgentinaApiSource(
        id="arca_afip_registracion",
        name="Registracion fiscal y tributaria",
        agency="ARCA / AFIP",
        base_url="https://www.afip.gob.ar/",
        docs_url="https://www.afip.gob.ar/",
        domains=("monotributo", "registracion fiscal", "impuestos", "cuit"),
        keywords=("arca", "afip", "monotributo", "autonomo", "registracion fiscal", "cuit", "iva", "ganancias"),
        status="fuente_web_oficial",
        integration="contextual",
        use_for="Derivar claims fiscales o de registracion vinculados con trabajo independiente y formalizacion.",
        caveat="No debe confundirse registracion fiscal con relacion laboral o seguridad social.",
    ),
    ArgentinaApiSource(
        id="oit_normas_trabajo",
        name="Normas internacionales del trabajo",
        agency="Organizacion Internacional del Trabajo",
        base_url="https://www.ilo.org/",
        docs_url="https://www.ilo.org/",
        domains=("trabajo decente", "convenios", "recomendaciones", "plataformas"),
        keywords=("oit", "organizacion internacional del trabajo", "trabajo decente", "convenio 190", "convenio 87", "convenio 98"),
        status="fuente_internacional",
        integration="contextual",
        use_for="Derivar claims sobre estandares laborales internacionales y trabajo decente.",
        caveat="Debe identificar convenio, recomendacion o informe exacto; OIT no reemplaza normativa argentina vigente.",
    ),
    ArgentinaApiSource(
        id="ign_territorio",
        name="IGN - Informacion geografica nacional",
        agency="Instituto Geografico Nacional",
        base_url="https://www.ign.gob.ar/",
        docs_url="https://www.ign.gob.ar/",
        domains=("cartografia", "territorio", "limites", "geografia"),
        keywords=("ign", "instituto geografico nacional", "cartografia", "limites", "territorio"),
        status="fuente_web_oficial",
        integration="contextual",
        use_for="Derivar claims territoriales cuando Georef no alcanza o se requiere cartografia oficial.",
        caveat="Normaliza territorio; no valida por si sola indicadores sociales o economicos.",
    ),
)


def match_argentina_apis(topic: str) -> list[ArgentinaApiSource]:
    lower = (topic or "").lower()
    if not lower:
        return []
    matches: list[ArgentinaApiSource] = []
    for source in ARGENTINA_API_SOURCES:
        if any(keyword in lower for keyword in source.keywords):
            matches.append(source)
    return matches


def api_status_counts() -> dict[str, int]:
    counts: dict[str, int] = {}
    for source in ARGENTINA_API_SOURCES:
        counts[source.integration] = counts.get(source.integration, 0) + 1
    return counts
