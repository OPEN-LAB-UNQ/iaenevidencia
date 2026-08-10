#!/usr/bin/env python3
"""Analisis del piloto de cobertura del extractor.

Responde la unica pregunta del piloto: de lo que los modelos escriben en el
bloque de afirmaciones verificables, ¿que captura el extractor y que se le pasa?

Se sabe de un caso previo: un modelo escribio «La tasa de desempleo promedio
mensual fue del 8,5% en el trimestre I de 2023» -- una tasa laboral con
trimestre, contrastable contra EPH -- y el extractor la registro como cero
claims, porque reconoce «primer trimestre de 2023» pero no «trimestre I de
2023». Este script busca todos los casos de esa familia.

Metodo: para cada linea del bloque verificable se corre el extractor sobre esa
linea sola. Si la linea contiene material datable -- un porcentaje, un monto o
una referencia temporal -- y no produce ningun claim, se la reporta como
perdida. Es una heuristica de deteccion, no un veredicto: la lista resultante
se lee a mano.

Uso:
    python scripts/analizar_piloto.py                  # el dia de hoy
    python scripts/analizar_piloto.py --fecha 2026-08-10
    python scripts/analizar_piloto.py --muestra 60     # ademas, CSV para anotar
"""
from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verificador.extractor import ClaimExtractor, bloque_verificable  # noqa: E402
from verificador.validators.registry import OfficialSourceValidator  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
REPORTES = RAIZ / "data" / "reports"

#: Senales de que una linea contiene material potencialmente contrastable.
RE_PORCENTAJE = re.compile(r"\d+[.,]?\d*\s*(%|por ciento)", re.I)
RE_MONTO = re.compile(r"\$\s?\d|\bARS\b|\bUSD\b|millones|miles de millones", re.I)
RE_ANIO = re.compile(r"\b(19|20)\d{2}\b")
RE_MES = re.compile(
    r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\b",
    re.I,
)
RE_TRIMESTRE = re.compile(r"trimestre|\bQ[1-4]\b|\bI{1,3}V?\b", re.I)
RE_LEY = re.compile(r"\bley\s*n?[°º]?\s*\d{2}\.?\d{3}\b", re.I)


def senales(linea: str) -> list[str]:
    out = []
    if RE_PORCENTAJE.search(linea):
        out.append("porcentaje")
    if RE_MONTO.search(linea):
        out.append("monto")
    if RE_ANIO.search(linea):
        out.append("año")
    if RE_MES.search(linea):
        out.append("mes")
    if RE_TRIMESTRE.search(linea):
        out.append("trimestre")
    if RE_LEY.search(linea):
        out.append("ley")
    return out


def _fecha_iso(created_at) -> str:
    """Los reportes guardan created_at como dd/mm/aaaa hh:mm; se normaliza a ISO."""
    cabeza = str(created_at or "").strip()[:10]
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", cabeza):
        dia, mes, anio = cabeza.split("/")
        return anio + "-" + mes + "-" + dia
    return cabeza


def reportes_de(fecha: str) -> list[Path]:
    salida = []
    for ruta in sorted(REPORTES.glob("*.json")):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        if _fecha_iso(d.get("created_at")) == fecha:
            salida.append(ruta)
    return salida


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fecha", default=date.today().isoformat())
    parser.add_argument("--muestra", type=int, default=0)
    parser.add_argument("--semilla", type=int, default=20260810)
    args = parser.parse_args()

    rutas = reportes_de(args.fecha)
    if not rutas:
        print(f"no hay reportes del {args.fecha}", file=sys.stderr)
        return 1

    extractor = ClaimExtractor(None)
    validator = OfficialSourceValidator()

    formato = collections.Counter()
    abstenciones = collections.Counter()
    claims_por_modelo = collections.Counter()
    veredictos = collections.Counter()
    perdidas: list[dict] = []
    capturadas = 0
    para_anotar: list[dict] = []

    for ruta in rutas:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        tema = str(d.get("topic") or "")[:40]
        for m in d.get("models") or []:
            nombre = str(m.get("name") or "")
            texto = m.get("text") or ""
            bloque = bloque_verificable(texto)

            if bloque is None:
                formato[(nombre, "incumple")] += 1
                continue
            formato[(nombre, "cumple")] += 1
            if bloque == "":
                abstenciones[nombre] += 1
                continue

            for linea in bloque.splitlines():
                limpia = linea.strip().lstrip("-*• ").strip()
                if len(limpia) < 15:
                    continue
                claims = [c for c in extractor._extract_locally(limpia)]
                marcas = senales(limpia)
                if claims:
                    capturadas += len(claims)
                    claims_por_modelo[nombre] += len(claims)
                    for c in claims:
                        r = validator.validate(c)
                        veredictos[r.verdict] += 1
                        para_anotar.append({
                            "modelo": nombre, "tema": tema, "linea": limpia,
                            "metrica": c.metric or "", "periodo": c.period or "",
                            "valor": c.value, "veredicto": r.verdict,
                        })
                elif marcas:
                    perdidas.append({
                        "modelo": nombre, "tema": tema,
                        "senales": ",".join(marcas), "linea": limpia,
                    })

    print("=" * 74)
    print(f"PILOTO DE COBERTURA DEL EXTRACTOR — {args.fecha}")
    print("=" * 74)
    print(f"reportes: {len(rutas)}")
    print()

    print("--- cumplimiento del formato de dos bloques ---")
    modelos = sorted({n for n, _ in formato})
    for n in modelos:
        cumple, incumple = formato[(n, "cumple")], formato[(n, "incumple")]
        print(f"  {n:9} cumple {cumple}/{cumple + incumple}"
              f"   abstuvo {abstenciones[n]}   claims {claims_por_modelo[n]}")
    print()

    print("--- veredictos de lo capturado ---")
    total = sum(veredictos.values()) or 1
    for k in ("verificado", "refutado", "sin_dato"):
        print(f"  {k:11} {veredictos[k]:4}  ({round(100 * veredictos[k] / total, 1)}%)")
    print()

    print("=" * 74)
    print(f"LINEAS CON MATERIAL DATABLE QUE EL EXTRACTOR NO CAPTURO: {len(perdidas)}")
    print("=" * 74)
    if not perdidas:
        print("  ninguna — el extractor capturo todo lo que traia señales")
    else:
        cobertura = round(100 * capturadas / (capturadas + len(perdidas)), 1)
        print(f"  capturadas {capturadas} | perdidas {len(perdidas)} | cobertura aparente {cobertura}%")
        print()
        por_senal = collections.Counter(p["senales"] for p in perdidas)
        print("  agrupadas por tipo de señal:")
        for s, n in por_senal.most_common():
            print(f"    {n:3}  {s}")
        print()
        print("  casos (revisar a mano):")
        for p in perdidas[:25]:
            print(f"    [{p['modelo']}] ({p['senales']})")
            print(f"       {p['linea'][:104]}")

    if args.muestra and para_anotar:
        random.seed(args.semilla)
        muestra = random.sample(para_anotar, min(args.muestra, len(para_anotar)))
        destino = RAIZ / "data" / "auditoria_extractor" / f"muestra_piloto_{args.fecha}.csv"
        destino.parent.mkdir(parents=True, exist_ok=True)
        campos = ["id", "modelo", "tema", "linea", "metrica", "periodo", "valor", "veredicto",
                  "ANOT_es_afirmacion_factual", "ANOT_metrica_correcta", "ANOT_periodo_correcto", "ANOT_notas"]
        with destino.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=campos)
            w.writeheader()
            for i, fila in enumerate(muestra, 1):
                w.writerow({"id": i, **fila, "ANOT_es_afirmacion_factual": "",
                            "ANOT_metrica_correcta": "", "ANOT_periodo_correcto": "", "ANOT_notas": ""})
        print()
        print(f"muestra para anotar: {len(muestra)} filas -> {destino}")
        print("Completar las columnas ANOT_ con si / no / na, en copias separadas por anotador.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
