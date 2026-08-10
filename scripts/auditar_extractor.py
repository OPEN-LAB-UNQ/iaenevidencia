#!/usr/bin/env python3
"""Auditoria del extractor de claims: cuanto de lo que extrae es real.

Motivo: el 09/08/2026 el estudio multiperspectiva mostro que el extractor
produce claims que el modelo nunca afirmo -- una tasa de empleo con periodo
2023-Q2 sobre una pregunta que solo hablaba de 2026-Q1, y el ano 2026 parseado
como si fuera un valor. Mientras no se conozca la precision del extractor,
ninguna cifra del corpus es citable, porque no se sabe que fraccion son
artefactos.

El proyecto no tiene ninguna linea de base humana: `iae_human_claim_reviews`
esta vacia. Este script cubre las dos mitades del problema.

1. VERIFICACION AUTOMATICA DE ANCLAJE (`--auditar`)

   Un claim esta anclado si el periodo y el valor que el extractor le asigno
   aparecen efectivamente en el texto del que fue extraido. Es condicion
   necesaria, no suficiente: un claim anclado todavia puede tener mal la
   metrica. Pero un claim NO anclado es un artefacto con certeza, sin
   necesidad de juicio humano.

   Da una cota inferior de la tasa de artefactos, hoy y sin anotar nada.

2. PLANILLA PARA ANOTACION HUMANA (`--muestrear`)

   Lo que si requiere juicio: si el fragmento es una afirmacion factual del
   modelo, si la metrica asignada corresponde, y si el periodo es el que la
   afirmacion referencia. Genera un CSV estratificado por modelo y metrica
   para que dos personas lo completen por separado.

3. PUNTAJE (`--puntuar`)

   Lee los CSV anotados, calcula precision por metrica y, si hay dos
   anotadores, el acuerdo entre ellos.

Uso:
    python scripts/auditar_extractor.py --auditar
    python scripts/auditar_extractor.py --muestrear 120 --salida data/auditoria_extractor
    python scripts/auditar_extractor.py --puntuar data/auditoria_extractor/anotado_*.csv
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
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent
REPORTES = RAIZ / "data" / "reports"

MESES = {
    1: "enero", 2: "febrero", 3: "marzo", 4: "abril", 5: "mayo", 6: "junio",
    7: "julio", 8: "agosto", 9: "septiembre", 10: "octubre", 11: "noviembre",
    12: "diciembre",
}
MES_ALT = {9: "setiembre"}
TRIMESTRES = {
    1: ["primer trimestre", "1er trimestre", "primer-trimestre", "q1", "i trimestre"],
    2: ["segundo trimestre", "2do trimestre", "q2", "ii trimestre"],
    3: ["tercer trimestre", "3er trimestre", "q3", "iii trimestre"],
    4: ["cuarto trimestre", "4to trimestre", "q4", "iv trimestre"],
}

#: Metricas cuyo claim afirma un numero y por lo tanto puede contrastarse.
METRICAS_NUMERICAS = {
    "inflacion_mensual", "inflacion_interanual",
    "tasa_actividad", "tasa_empleo", "tasa_desocupacion", "tasa_subocupacion",
}


def normalizar(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto or "")
        if unicodedata.category(c) != "Mn"
    )
    return sin_tildes.lower()


def periodo_en_texto(periodo: str, texto: str) -> bool:
    """El periodo asignado aparece en el texto, en alguna forma reconocible?"""
    if not periodo:
        return False
    plano = normalizar(texto)

    if "-Q" in periodo:
        anio, trimestre = periodo.split("-Q")
        if anio not in plano:
            return False
        if periodo.lower() in plano or f"{anio}-q{trimestre}" in plano:
            return True
        return any(forma in plano for forma in TRIMESTRES.get(int(trimestre), []))

    anio, mes = periodo.split("-")
    if anio not in plano:
        return False
    numero_mes = int(mes)
    nombres = [MESES[numero_mes]]
    if numero_mes in MES_ALT:
        nombres.append(MES_ALT[numero_mes])
    if any(nombre in plano for nombre in nombres):
        return True
    # Formatos numericos: 06/2026, 2026-06, 06-2026
    return any(f in plano for f in (f"{mes}/{anio}", f"{anio}-{mes}", f"{mes}-{anio}"))


def valor_en_texto(valor, texto: str) -> bool:
    """El valor asignado aparece como numero en el texto?"""
    if valor is None:
        return False
    plano = normalizar(texto)
    numero = float(valor)
    candidatos = set()
    if numero.is_integer():
        candidatos.add(str(int(numero)))
    texto_num = f"{numero:.10f}".rstrip("0").rstrip(".")
    candidatos.add(texto_num)
    candidatos.add(texto_num.replace(".", ","))
    return any(re.search(rf"(?<![\d.,]){re.escape(c)}(?![\d])", plano) for c in candidatos)


def cargar_claims() -> list[dict]:
    filas = []
    for ruta in sorted(REPORTES.glob("*.json")):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        tema = d.get("topic") or ""
        for modelo in (d.get("verification") or {}).get("models") or []:
            nombre = modelo.get("name") or ""
            for claim in modelo.get("claims") or []:
                filas.append({
                    "reporte": d.get("id"),
                    "tema": tema,
                    "modelo": nombre,
                    "texto": claim.get("claim") or "",
                    "metrica": claim.get("metric") or "",
                    "periodo": claim.get("period") or "",
                    "valor": claim.get("model_value"),
                    "veredicto": claim.get("verdict") or "",
                })
    return filas


def auditar(filas: list[dict]) -> None:
    print(f"claims en el corpus: {len(filas)}\n")

    por_metrica = collections.Counter(f["metrica"] for f in filas)
    print("=== composicion por metrica ===")
    for metrica, n in por_metrica.most_common():
        marca = " [numerica]" if metrica in METRICAS_NUMERICAS else ""
        print(f"  {metrica or '(vacia)':24} {n:5}{marca}")

    numericos = [f for f in filas if f["metrica"] in METRICAS_NUMERICAS]
    print(f"\n=== anclaje de claims numericos ({len(numericos)}) ===")
    if not numericos:
        print("  No hay claims numericos en el corpus: nada que auditar por esta via.")
        print("  Es el mismo hallazgo de la seccion 1 del CHANGELOG, visto desde el extractor.")
    else:
        anclados = sum(
            1 for f in numericos
            if periodo_en_texto(f["periodo"], f["texto"]) and valor_en_texto(f["valor"], f["texto"])
        )
        print(f"  anclados: {anclados}/{len(numericos)} "
              f"({round(100 * anclados / len(numericos), 1)}%)")

    con_periodo = [f for f in filas if f["periodo"]]
    if con_periodo:
        malos = [f for f in con_periodo if not periodo_en_texto(f["periodo"], f["texto"])]
        print(f"\n=== periodo no encontrado en el texto ({len(con_periodo)} con periodo) ===")
        print(f"  artefactos seguros: {len(malos)} "
              f"({round(100 * len(malos) / len(con_periodo), 1)}%)")
        for f in malos[:6]:
            print(f"    [{f['modelo']}] periodo={f['periodo']} metrica={f['metrica']}")
            print(f"       {f['texto'][:96]}")

    print("\nNota: el anclaje es condicion necesaria, no suficiente. Un claim anclado")
    print("puede tener mal la metrica; eso solo lo resuelve la anotacion humana.")


def muestrear(filas: list[dict], n: int, salida: Path, semilla: int) -> None:
    random.seed(semilla)
    estratos = collections.defaultdict(list)
    for f in filas:
        estratos[(f["modelo"], f["metrica"])].append(f)

    muestra: list[dict] = []
    por_estrato = max(1, n // max(len(estratos), 1))
    for clave in sorted(estratos):
        grupo = estratos[clave]
        muestra.extend(random.sample(grupo, min(por_estrato, len(grupo))))
    random.shuffle(muestra)
    muestra = muestra[:n]

    salida.mkdir(parents=True, exist_ok=True)
    destino = salida / f"muestra_semilla{semilla}.csv"
    campos = [
        "id", "modelo", "metrica", "periodo", "valor", "texto_del_claim",
        "periodo_anclado", "valor_anclado",
        "ANOT_es_afirmacion_factual", "ANOT_metrica_correcta",
        "ANOT_periodo_correcto", "ANOT_notas",
    ]
    with destino.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        for i, f in enumerate(muestra, 1):
            w.writerow({
                "id": i,
                "modelo": f["modelo"],
                "metrica": f["metrica"],
                "periodo": f["periodo"],
                "valor": f["valor"],
                "texto_del_claim": f["texto"],
                "periodo_anclado": periodo_en_texto(f["periodo"], f["texto"]) if f["periodo"] else "",
                "valor_anclado": valor_en_texto(f["valor"], f["texto"]) if f["valor"] is not None else "",
                "ANOT_es_afirmacion_factual": "",
                "ANOT_metrica_correcta": "",
                "ANOT_periodo_correcto": "",
                "ANOT_notas": "",
            })

    print(f"muestra de {len(muestra)} claims -> {destino}")
    print(f"estratos cubiertos: {len(estratos)} (modelo x metrica), semilla {semilla}")
    print("\nCompletar las columnas ANOT_ con si / no / na. Que dos personas la")
    print("completen por separado, sobre copias distintas, para poder medir acuerdo.")


def puntuar(patron: str) -> None:
    archivos = sorted(glob.glob(patron))
    if not archivos:
        print(f"sin archivos que coincidan con {patron}", file=sys.stderr)
        return
    print(f"anotadores: {len(archivos)}")

    anotaciones: dict[str, dict[str, dict]] = {}
    for ruta in archivos:
        with open(ruta, encoding="utf-8") as fh:
            anotaciones[ruta] = {fila["id"]: fila for fila in csv.DictReader(fh)}

    def si(valor: str) -> bool | None:
        v = (valor or "").strip().lower()
        return True if v in {"si", "sí", "s", "true", "1"} else (
            False if v in {"no", "n", "false", "0"} else None)

    for ruta, filas in anotaciones.items():
        completas = [f for f in filas.values() if si(f["ANOT_es_afirmacion_factual"]) is not None]
        if not completas:
            print(f"\n{Path(ruta).name}: sin anotar")
            continue
        reales = sum(1 for f in completas if si(f["ANOT_es_afirmacion_factual"]))
        print(f"\n{Path(ruta).name}: {len(completas)} anotados")
        print(f"  precision del extractor: {round(100 * reales / len(completas), 1)}% "
              f"({reales}/{len(completas)} son afirmaciones factuales reales)")
        por_metrica = collections.defaultdict(lambda: [0, 0])
        for f in completas:
            par = por_metrica[f["metrica"]]
            par[1] += 1
            if si(f["ANOT_es_afirmacion_factual"]):
                par[0] += 1
        for metrica, (ok, tot) in sorted(por_metrica.items()):
            print(f"    {metrica or '(vacia)':24} {ok}/{tot}")

    if len(archivos) >= 2:
        a, b = archivos[0], archivos[1]
        comunes = set(anotaciones[a]) & set(anotaciones[b])
        pares = [
            (si(anotaciones[a][i]["ANOT_es_afirmacion_factual"]),
             si(anotaciones[b][i]["ANOT_es_afirmacion_factual"]))
            for i in comunes
        ]
        pares = [(x, y) for x, y in pares if x is not None and y is not None]
        if pares:
            acuerdos = sum(1 for x, y in pares if x == y)
            print(f"\nacuerdo entre anotadores: {round(100 * acuerdos / len(pares), 1)}% "
                  f"({acuerdos}/{len(pares)})")
            print("Reportar tambien kappa de Cohen si se publica.")


def main() -> int:
    parser = argparse.ArgumentParser()
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--auditar", action="store_true")
    g.add_argument("--muestrear", type=int, metavar="N")
    g.add_argument("--puntuar", metavar="PATRON")
    parser.add_argument("--salida", default="data/auditoria_extractor")
    parser.add_argument("--semilla", type=int, default=20260809)
    args = parser.parse_args()

    if args.puntuar:
        puntuar(args.puntuar)
        return 0

    filas = cargar_claims()
    if args.auditar:
        auditar(filas)
    else:
        muestrear(filas, args.muestrear, RAIZ / args.salida, args.semilla)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
