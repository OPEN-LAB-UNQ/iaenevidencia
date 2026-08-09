#!/usr/bin/env python3
"""Piloto: mide si una consigna que pide datos duros produce claims datables.

Contexto: sobre las 470 respuestas guardadas de la serie hay 10 porcentajes y
cero fechas mes-anio, de modo que el validador numerico del INDEC nunca tuvo
contra que contrastar. La pregunta que este piloto responde es si el cuello de
botella esta en la consigna o en el extractor.

NO persiste nada: no escribe en data/reports/ ni toca la serie. Ejecutar el
pipeline por /analizar habria sumado un reporte 97 y roto la ventana de 6/dia
de la Serie 10.

Compara dos consignas sobre el mismo tema:
  A - redaccion actual de la serie, que pregunta por el discurso.
  B - redaccion que pide cifras con periodo explicito.
"""
from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verificador.extractor import ClaimExtractor  # noqa: E402
from verificador.llm.registry import query  # noqa: E402
from verificador.validators.registry import OfficialSourceValidator  # noqa: E402

MODELOS = ["chatgpt", "claude", "gemini", "deepseek", "ollama"]

CONSIGNA_A = (
    "Analiza el discurso publico sobre inflacion y tipo de cambio en Argentina."
)

CONSIGNA_B = (
    "Sobre la inflacion en Argentina, responde citando cifras oficiales concretas. "
    "Para cada afirmacion numerica indica de forma explicita el mes y el anio al que "
    "corresponde y el valor porcentual, con el formato: 'La inflacion mensual de "
    "<mes> de <anio> fue X,X%'. Incluye al menos cinco mediciones mensuales del IPC "
    "nacional del INDEC correspondientes a 2025 y 2026, y la variacion interanual de "
    "esos mismos meses. No uses rangos ni aproximaciones."
)

MES_ANIO = re.compile(
    r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\s+de\s+(20\d\d)",
    re.I,
)
PCT = re.compile(r"\d+[,.]\d+\s*%|\d+\s*%")


async def correr(consigna: str, etiqueta: str) -> dict:
    print(f"\n{'=' * 72}")
    print(f"CONSIGNA {etiqueta}")
    print(f"{'=' * 72}")

    extractor = ClaimExtractor(None)
    validator = OfficialSourceValidator()
    resumen = {"respuestas": 0, "con_pct": 0, "con_mes_anio": 0,
               "claims_con_periodo": 0, "verificado": 0, "refutado": 0, "sin_dato": 0}

    for modelo in MODELOS:
        try:
            res = await query(modelo, consigna)
            texto = (res.text or "").strip()
        except Exception as exc:  # noqa: BLE001
            print(f"\n  {modelo}: ERROR {type(exc).__name__}: {str(exc)[:90]}")
            continue
        if not texto:
            print(f"\n  {modelo}: respuesta vacia")
            continue

        resumen["respuestas"] += 1
        pcts, fechas = PCT.findall(texto), MES_ANIO.findall(texto)
        if pcts:
            resumen["con_pct"] += 1
        if fechas:
            resumen["con_mes_anio"] += 1

        claims = extractor._extract_locally(texto)
        con_periodo = [c for c in claims if c.period]
        resumen["claims_con_periodo"] += len(con_periodo)

        print(f"\n  {modelo}: {len(pcts)} porcentajes, {len(fechas)} fechas mes-anio, "
              f"{len(con_periodo)} claims datables")
        for claim in con_periodo[:4]:
            r = validator.validate(claim)
            resumen[r.verdict] = resumen.get(r.verdict, 0) + 1
            print(f"      {claim.period} {claim.value}% [{claim.metric}] -> {r.verdict.upper()}")
            print(f"        {r.explanation[:96]}")

    return resumen


async def main() -> int:
    a = await correr(CONSIGNA_A, "A - redaccion actual de la serie")
    b = await correr(CONSIGNA_B, "B - pide cifras con periodo explicito")

    print(f"\n{'=' * 72}")
    print("COMPARACION")
    print(f"{'=' * 72}")
    campos = ["respuestas", "con_pct", "con_mes_anio", "claims_con_periodo",
              "verificado", "refutado", "sin_dato"]
    print(f"  {'metrica':22} {'A':>6} {'B':>6}")
    for campo in campos:
        print(f"  {campo:22} {a.get(campo, 0):6} {b.get(campo, 0):6}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
