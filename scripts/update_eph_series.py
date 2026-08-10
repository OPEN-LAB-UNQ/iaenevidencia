#!/usr/bin/env python3
"""Actualiza EPH_LABOR_MARKET desde la API oficial de series de tiempo.

Fuente: apis.datos.gob.ar, INDEC, Encuesta Permanente de Hogares continua,
total de aglomerados urbanos, frecuencia trimestral.

  tasa_actividad      43.2_ECTAT_0_T_33
  tasa_empleo         44.2_ECTET_0_T_30
  tasa_desocupacion   45.2_ECTDT_0_T_33
  tasa_subocupacion   46.2_ECTST_0_T_36

La API publica las tasas como proporcion (0.486), no como porcentaje. Se
multiplican por 100 y se redondean a un decimal, que es como INDEC las informa.
El metodo quedo validado contra el trimestre cargado a mano el 09/08/2026:
los cuatro valores de 2026-Q1 coinciden exactamente.

Motivo de la carga historica: hasta el 10/08/2026 la tabla tenia un unico
trimestre. Los modelos citan tasas de 2023 y 2024, de modo que toda afirmacion
laboral caia en sin_dato por falta de serie, no por error del modelo.

Como el del IPC, el script aborta si la API contradice un dato ya cargado en
lugar de pisarlo, y es reejecutable.

Uso:
    python scripts/update_eph_series.py [--dry-run] [--desde 2015-Q1]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

SERIES = {
    "tasa_actividad": "43.2_ECTAT_0_T_33",
    "tasa_empleo": "44.2_ECTET_0_T_30",
    "tasa_desocupacion": "45.2_ECTDT_0_T_33",
    "tasa_subocupacion": "46.2_ECTST_0_T_36",
    # Asalariados sin descuento jubilatorio: la medida de informalidad que los
    # modelos citan al hablar de empleo no registrado.
    "tasa_informalidad": "52.2_ASDJ_0_0_37",
}

TARGET = Path(__file__).resolve().parent.parent / "verificador" / "data_sources.py"
BEGIN = "# BEGIN EPH_LABOR_MARKET (generado por scripts/update_eph_series.py)"
END = "# END EPH_LABOR_MARKET"


def traer(serie_id: str) -> dict[str, float]:
    url = (
        "https://apis.datos.gob.ar/series/api/series/"
        f"?ids={serie_id}&format=json&limit=5000&sort=asc"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "IAEvidencia/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.load(resp)
    salida = {}
    for fecha, valor in payload["data"]:
        if valor is None:
            continue
        anio, mes, _ = fecha.split("-")
        trimestre = (int(mes) - 1) // 3 + 1
        salida[f"{anio}-Q{trimestre}"] = round(float(valor) * 100, 1)
    return salida


def leer_actual(fuente: str) -> dict[str, dict[str, float]]:
    bloque = re.search(r"EPH_LABOR_MARKET = \{(.*?)\n\}", fuente, re.DOTALL)
    if not bloque:
        return {}
    actual: dict[str, dict[str, float]] = {}
    for metrica, cuerpo in re.findall(r'"(\w+)":\s*\{([^}]*)\}', bloque.group(1)):
        actual[metrica] = {
            p: float(v)
            for p, v in re.findall(r'"(\d{4}-Q[1-4])":\s*([\d.]+)', cuerpo)
        }
    return actual


def render(datos: dict[str, dict[str, float]]) -> str:
    lineas = [BEGIN, "EPH_LABOR_MARKET = {"]
    for metrica in SERIES:
        lineas.append(f'    "{metrica}": {{')
        for periodo in sorted(datos[metrica]):
            lineas.append(f'        "{periodo}": {datos[metrica][periodo]},')
        lineas.append("    },")
    lineas.append("}")
    lineas.append(END)
    return "\n".join(lineas)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--desde", default="2015-Q1",
                        help="trimestre mas antiguo a conservar (default 2015-Q1)")
    args = parser.parse_args()

    fuente = TARGET.read_text(encoding="utf-8")
    actual = leer_actual(fuente)
    if not actual:
        print("No se encontro EPH_LABOR_MARKET en data_sources.py", file=sys.stderr)
        return 1

    traido = {m: traer(sid) for m, sid in SERIES.items()}

    conflictos = []
    for metrica, periodos in actual.items():
        for periodo, valor in periodos.items():
            nuevo = traido.get(metrica, {}).get(periodo)
            if nuevo is not None and nuevo != valor:
                conflictos.append((metrica, periodo, valor, nuevo))
    if conflictos:
        print("ABORTA: la API contradice datos ya cargados (revisar a mano):", file=sys.stderr)
        for metrica, periodo, viejo, nuevo in conflictos:
            print(f"  {metrica} {periodo}: cargado={viejo} api={nuevo}", file=sys.stderr)
        return 2

    recortado = {
        m: {p: v for p, v in d.items() if p >= args.desde}
        for m, d in traido.items()
    }

    cobertura = {m: len(d) for m, d in recortado.items()}
    if len(set(cobertura.values())) != 1:
        print(f"ABORTA: las metricas no cubren los mismos trimestres: {cobertura}", file=sys.stderr)
        return 3

    antes = len(next(iter(actual.values()), {}))
    despues = next(iter(cobertura.values()))
    ultimo = max(next(iter(recortado.values())))
    print(f"trimestres por metrica: {antes} -> {despues}")
    print(f"rango: {args.desde} a {ultimo}")

    bloque = render(recortado)
    if BEGIN in fuente:
        actualizado = re.sub(
            re.escape(BEGIN) + r".*?" + re.escape(END), bloque, fuente, flags=re.DOTALL
        )
    else:
        actualizado = re.sub(
            r"EPH_LABOR_MARKET = \{.*?\n\}", bloque, fuente, count=1, flags=re.DOTALL
        )

    if args.dry_run:
        print("(dry-run: no se escribio nada)")
        return 0

    TARGET.write_text(actualizado, encoding="utf-8")
    print(f"escrito {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
