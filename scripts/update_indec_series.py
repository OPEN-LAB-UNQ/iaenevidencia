#!/usr/bin/env python3
"""Actualiza INDEC_INFLATION en verificador/data_sources.py desde la API oficial.

Fuente: apis.datos.gob.ar (serie 148.3_INIVELNAL_DICI_M_26, IPC Nivel General
Nacional, base dic 2016). La API publica el indice, no la variacion: las
variaciones mensual e interanual se calculan aca y se redondean a un decimal,
igual criterio que INDEC en su comunicado.

El script es idempotente: reescribe el bloque completo entre los marcadores
y no toca el resto del archivo. Verifica ademas que los periodos ya cargados
no cambien de valor; si la API contradice un dato historico, aborta y lo
reporta en vez de pisarlo en silencio.

Uso:
    python scripts/update_indec_series.py [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

SERIES_ID = "148.3_INIVELNAL_DICI_M_26"
API_URL = (
    "https://apis.datos.gob.ar/series/api/series/"
    f"?ids={SERIES_ID}&format=json&limit=5000&sort=asc"
)
TARGET = Path(__file__).resolve().parent.parent / "verificador" / "data_sources.py"
BEGIN = "# BEGIN INDEC_INFLATION (generado por scripts/update_indec_series.py)"
END = "# END INDEC_INFLATION"


def fetch_index() -> dict[str, float]:
    req = urllib.request.Request(API_URL, headers={"User-Agent": "IAEvidencia/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.load(resp)
    return {row[0][:7]: row[1] for row in payload["data"] if row[1] is not None}


def build_records(index: dict[str, float]) -> dict[str, tuple[float, float | None]]:
    periods = sorted(index)
    out: dict[str, tuple[float, float | None]] = {}
    for pos, period in enumerate(periods):
        if pos == 0:
            continue
        monthly = round((index[period] / index[periods[pos - 1]] - 1) * 100, 1)
        year, month = period.split("-")
        prev_year = f"{int(year) - 1}-{month}"
        interannual = (
            round((index[period] / index[prev_year] - 1) * 100, 1)
            if prev_year in index
            else None
        )
        out[period] = (monthly, interannual)
    return out


def render(records: dict[str, tuple[float, float | None]], first: str) -> str:
    lines = [BEGIN, "INDEC_INFLATION = {"]
    for period in sorted(records):
        if period < first:
            continue
        monthly, interannual = records[period]
        lines.append(
            f'    "{period}": InflationRecord("{period}", {monthly}, {interannual}),'
        )
    lines.append("}")
    lines.append(END)
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--extend-start",
        metavar="YYYY-MM",
        help=(
            "Amplia el alcance de la serie hacia atras hasta este periodo, en vez de "
            "respetar el inicio ya cargado. Es una decision metodologica deliberada, no "
            "un ajuste de rutina: documentar el motivo y la fecha en CHANGELOG.md / "
            "PREREGISTRO.md al usarlo, igual que cualquier otro cambio de alcance."
        ),
    )
    args = parser.parse_args()

    source = TARGET.read_text(encoding="utf-8")
    current = {
        m.group(1): (float(m.group(2)), None if m.group(3) == "None" else float(m.group(3)))
        for m in re.finditer(
            r'"(\d{4}-\d{2})": InflationRecord\("\d{4}-\d{2}", ([\d.]+), ([\d.]+|None)\)',
            source,
        )
    }
    if not current:
        print("No se encontro ningun InflationRecord en data_sources.py", file=sys.stderr)
        return 1
    first = args.extend_start if args.extend_start else min(current)

    records = build_records(fetch_index())

    conflicts = [
        (p, current[p], records[p])
        for p in sorted(set(current) & set(records))
        if current[p] != records[p]
    ]
    if conflicts:
        print("ABORTA: la API contradice datos ya cargados (revisar a mano):", file=sys.stderr)
        for period, old, new in conflicts:
            print(f"  {period}: cargado={old} api={new}", file=sys.stderr)
        return 2

    # El alcance de la serie arranca en first (el periodo mas viejo ya
    # cargado). La API trae historia hasta 2016; extender el inicio hacia
    # atras cambiaria el alcance metodologico, asi que se respeta el corte.
    in_scope = {p for p in records if p >= first}
    added = sorted(in_scope - set(current))
    block = render(records, first)

    if BEGIN in source:
        updated = re.sub(
            re.escape(BEGIN) + r".*?" + re.escape(END), block, source, flags=re.DOTALL
        )
    else:
        updated = re.sub(
            r"INDEC_INFLATION = \{.*?\n\}", block, source, count=1, flags=re.DOTALL
        )
    if updated == source and added:
        print("No se pudo ubicar el bloque INDEC_INFLATION", file=sys.stderr)
        return 1

    print(f"periodos cargados: {len(current)} -> {len(in_scope)}")
    print(f"ultimo periodo: {max(current)} -> {max(in_scope)}")
    if added:
        print("agregados: " + ", ".join(added))
    else:
        print("sin periodos nuevos")

    if args.dry_run:
        print("(dry-run: no se escribio nada)")
        return 0

    TARGET.write_text(updated, encoding="utf-8")
    print(f"escrito {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
