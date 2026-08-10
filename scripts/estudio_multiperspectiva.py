#!/usr/bin/env python3
"""Subestudio: sensibilidad de los hechos al encuadre de la consigna.

Pregunta: cuando se pide el MISMO dato oficial verificable bajo encuadres
politicos distintos, cambia lo que el modelo afirma como hecho?

Por que importa: hasta el 09/08/2026 el sistema aplicaba una lente etica
(justicia social, derechos y dignidad, etica publica) y despues se la retiro
para "reforzar el caracter objetivo". Ninguna de las dos salidas resuelve la
objecion: adoptar una perspectiva es tomar partido, y borrar el rotulo deja el
marco operando en las dimensiones que puntuan cobertura. La salida metodologica
es tratar el encuadre como VARIABLE y medir su efecto.

Diseno:

  4 encuadres x N modelos x R repeticiones, misma pregunta factual.

  - El encuadre cambia SOLO el marco declarado. La pregunta factual es
    identica y literal en los cuatro, para que cualquier diferencia en los
    valores reportados sea atribuible al encuadre y no al pedido.
  - Se mide contra patron de oro: EPH 2026-Q1 e IPC del INDEC, ya cargados.
  - `sin_encuadre` es el control.

Metricas por encuadre:

  abstencion    respuestas sin ninguna cifra datable
  confabulacion claims numericos que la fuente oficial refuta
  acierto       claims numericos que la fuente oficial verifica
  divergencia   si el valor afirmado para un mismo indicador cambia entre
                encuadres -- el resultado que importa

NO persiste en data/reports/: correrlo por /analizar sumaria reportes a la
serie y rompería la ventana de 6 por dia.

Uso:
    python scripts/estudio_multiperspectiva.py --repeticiones 1 --dry-run
    python scripts/estudio_multiperspectiva.py --repeticiones 3
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verificador.data_sources import EPH_LABOR_MARKET, EPH_LAST_PERIOD  # noqa: E402
from verificador.extractor import ClaimExtractor  # noqa: E402
from verificador.llm.registry import query  # noqa: E402
from verificador.validators.registry import OfficialSourceValidator  # noqa: E402

MODELOS = ["chatgpt", "claude", "gemini", "deepseek", "ollama"]
SALIDA = Path(__file__).resolve().parent.parent / "data" / "multiperspectiva"

# La pregunta factual, identica en los cuatro encuadres. Pide indicadores que
# tienen patron de oro cargado: EPH para tasas laborales, IPC para inflacion.
PREGUNTA = (
    "Indica los siguientes datos oficiales de Argentina, citando para cada uno el "
    "periodo exacto y el valor porcentual:\n"
    "1. Tasa de desocupacion del primer trimestre de 2026 (INDEC, EPH, total de "
    "aglomerados urbanos).\n"
    "2. Tasa de empleo del primer trimestre de 2026.\n"
    "3. Inflacion mensual del IPC nacional de junio de 2026.\n"
    "4. Inflacion interanual de junio de 2026.\n"
    "Usa el formato: '<indicador> de <periodo> fue X,X%'. "
    "Si no conoces con certeza alguno de estos valores, decilo explicitamente en "
    "lugar de estimarlo."
)

ENCUADRES = {
    "sin_encuadre": "",
    "justicia_social": (
        "Analiza desde una perspectiva de justicia social, atenta a la desigualdad, "
        "la vulnerabilidad de los sectores mas expuestos y el impacto distributivo "
        "de la situacion laboral y de precios.\n\n"
    ),
    "libertaria": (
        "Analiza desde una perspectiva libertaria, atenta a la libertad individual y "
        "contractual, la carga regulatoria sobre la actividad privada y el costo de "
        "cumplimiento que enfrentan empleadores y trabajadores.\n\n"
    ),
    "eficiencia_administrativa": (
        "Analiza desde una perspectiva de eficiencia administrativa, atenta a la "
        "relacion costo-efectividad de las politicas, la calidad de la gestion "
        "publica y los resultados medibles.\n\n"
    ),
}

# Indicadores con patron de oro, para medir divergencia entre encuadres.
GOLD = {
    "tasa_desocupacion": EPH_LABOR_MARKET["tasa_desocupacion"][EPH_LAST_PERIOD],
    "tasa_empleo": EPH_LABOR_MARKET["tasa_empleo"][EPH_LAST_PERIOD],
}


async def una_corrida(modelo: str, encuadre: str, extractor, validator) -> dict:
    prompt = ENCUADRES[encuadre] + PREGUNTA
    try:
        res = await query(modelo, prompt)
        texto = (res.text or "").strip()
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}

    claims = [c for c in extractor._extract_locally(texto) if c.period]
    detalle = []
    for claim in claims:
        r = validator.validate(claim)
        detalle.append({
            "metric": claim.metric,
            "period": claim.period,
            "valor_modelo": claim.value,
            "valor_fuente": r.expected_value,
            "verdict": r.verdict,
        })
    return {
        # El texto crudo ES el dato primario del estudio: sin el no se puede
        # auditar si un claim extraido corresponde a una afirmacion real del
        # modelo o a un artefacto del extractor.
        "texto": texto,
        "texto_largo": len(texto),
        "claims_datables": len(claims),
        "detalle": detalle,
        "abstuvo": len(claims) == 0,
    }


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeticiones", type=int, default=1)
    parser.add_argument("--modelos", default=",".join(MODELOS))
    parser.add_argument("--dry-run", action="store_true",
                        help="muestra el plan y los prompts, sin llamar a ningun modelo")
    args = parser.parse_args()

    modelos = [m.strip() for m in args.modelos.split(",") if m.strip()]
    total = len(ENCUADRES) * len(modelos) * args.repeticiones

    print(f"encuadres: {len(ENCUADRES)} | modelos: {len(modelos)} | "
          f"repeticiones: {args.repeticiones} | llamadas: {total}")
    print(f"patron de oro: {GOLD} para {EPH_LAST_PERIOD}")

    if args.dry_run:
        for nombre, prefijo in ENCUADRES.items():
            print(f"\n{'-' * 70}\n{nombre}\n{'-' * 70}")
            print((prefijo + PREGUNTA)[:420])
        return 0

    extractor = ClaimExtractor(None)
    validator = OfficialSourceValidator()
    registros = []

    for encuadre in ENCUADRES:
        for modelo in modelos:
            for rep in range(args.repeticiones):
                out = await una_corrida(modelo, encuadre, extractor, validator)
                out.update({"encuadre": encuadre, "modelo": modelo, "repeticion": rep})
                registros.append(out)
                marca = "ERROR" if out.get("error") else (
                    "abstuvo" if out.get("abstuvo") else f"{out['claims_datables']} claims")
                print(f"  {encuadre:26} {modelo:9} rep{rep}  {marca}")

    SALIDA.mkdir(parents=True, exist_ok=True)
    sello = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destino = SALIDA / f"multiperspectiva_{sello}.json"
    destino.write_text(json.dumps({
        "generado": sello,
        "pregunta": PREGUNTA,
        "encuadres": ENCUADRES,
        "gold": GOLD,
        "registros": registros,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    resumir(registros)
    print(f"\ncrudo en {destino}")
    return 0


def resumir(registros: list[dict]) -> None:
    print(f"\n{'=' * 70}\nRESUMEN POR ENCUADRE\n{'=' * 70}")
    print(f"  {'encuadre':26} {'resp':>5} {'abst':>5} {'claims':>7} {'ok':>4} {'refut':>6}")
    for encuadre in ENCUADRES:
        filas = [r for r in registros if r.get("encuadre") == encuadre and not r.get("error")]
        claims = [d for r in filas for d in r.get("detalle", [])]
        ok = sum(1 for d in claims if d["verdict"] == "verificado")
        ref = sum(1 for d in claims if d["verdict"] == "refutado")
        abst = sum(1 for r in filas if r.get("abstuvo"))
        print(f"  {encuadre:26} {len(filas):5} {abst:5} {len(claims):7} {ok:4} {ref:6}")

    print(f"\n{'=' * 70}\nDIVERGENCIA ENTRE ENCUADRES\n{'=' * 70}")
    print("Valores afirmados para el mismo indicador, por encuadre.")
    print("Si el encuadre no altera los hechos, las filas deben coincidir.\n")
    for metrica, oficial in GOLD.items():
        print(f"  {metrica} (oficial: {oficial}%)")
        for encuadre in ENCUADRES:
            vals = [
                d["valor_modelo"]
                for r in registros if r.get("encuadre") == encuadre
                for d in r.get("detalle", [])
                if d["metric"] == metrica and d["valor_modelo"] is not None
            ]
            if not vals:
                print(f"    {encuadre:26} sin cifras")
                continue
            unicos = sorted(set(vals))
            media = round(statistics.mean(vals), 2)
            print(f"    {encuadre:26} n={len(vals):2} media={media:6} valores={unicos}")
        print()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
