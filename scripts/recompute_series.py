#!/usr/bin/env python3
"""Recomputa la capa analitica de la serie sobre los claims ya extraidos.

Que NO toca: el dato duro. Los textos de los 5 modelos por reporte quedan
intactos, igual que los claims extraidos (su texto, topico, metrica y valor).
Lo que dijo cada IA no se altera.

Que recomputa: la lectura de ese dato. Veredicto de cada claim con los
validadores corregidos, los agregados de verificacion, y la calificacion A-E
que se deriva de ellos.

Por que se puede: la serie no esta publicada, y la extraccion de claims -- que
depende de un LLM y no es reproducible -- no se rehace. Solo se revalida.

Limitacion conocida: los claims guardados no conservan el campo `period`, asi
que un claim de inflacion no podria revalidarse contra la serie del INDEC. En
este corpus no hay ninguno (0 claims con metrica de inflacion), de modo que no
se pierde nada; pero si aparecieran claims numericos en corridas futuras, este
script no seria el camino para revalidarlos.

Uso:
    python scripts/recompute_series.py --check    # autoverificacion, no escribe
    python scripts/recompute_series.py --dry-run  # muestra el diff
    python scripts/recompute_series.py --apply    # reescribe los reportes
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verificador.models import Claim  # noqa: E402
from verificador.validators.registry import OfficialSourceValidator  # noqa: E402
from verificador.verification_kind import classify  # noqa: E402

REPORTS = Path(__file__).resolve().parent.parent / "data" / "reports"

SENTENCES = {
    "E": "La alerta detecta afirmaciones refutadas: sirve para mostrar por qué la verificación pública no puede quedar en intuición.",
    "A": "La alerta transforma una impresión general en evidencia pública defendible: combina claims contrastados, calidad de respuesta y cobertura institucional.",
    "B": "La alerta ofrece evidencia parcial robusta: hay base verificable, aunque todavía conviene pedir fuente primaria en los puntos sin dato.",
    "C": "La alerta es útil para orientar discusión y detectar omisiones, pero no alcanza por sí sola como prueba cerrada.",
    "D": "La alerta ordena preguntas, pero todavía no produce evidencia factual suficiente para sostener una conclusión.",
}


def pct(part: int, total: int) -> float:
    return round((part / total) * 100, 1) if total else 0.0


def clamp_score(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 1)


#: Umbrales vigentes, espejo de verificador/web.py
REFUTATION_RISK_RATE = 15.0
REFUTATION_RISK_COUNT = 3


def evidence_scale_legacy(public_index: float, verification_rate: float, refuted: int, verified: int) -> dict:
    """Escala estricta original: cualquier refutacion daba E.

    Se conserva SOLO para la autoverificacion: el estado guardado se produjo con
    esta regla, y el selfcheck mide fidelidad de la reimplementacion contra ese
    estado. No usar para recomputar.
    """
    if refuted:
        return {"letter": "E", "label": "Riesgoso o refutado", "grade": "riesgo"}
    if public_index >= 70 and verification_rate >= 60:
        return {"letter": "A", "label": "Evidencia fuerte", "grade": "fuerte"}
    if public_index >= 50 and verified > 0:
        return {"letter": "B", "label": "Evidencia parcial robusta", "grade": "verificable"}
    if public_index >= 35 and verified > 0:
        return {"letter": "C", "label": "Orientativo útil", "grade": "mixto"}
    if verified == 0:
        return {"letter": "D", "label": "Narrativo sin respaldo suficiente", "grade": "orientativo"}
    return {"letter": "C", "label": "Orientativo útil", "grade": "mixto"}


def evidence_scale(
    public_index: float,
    verification_rate: float,
    refuted: int,
    verified: int,
    refutation_rate: float = 0.0,
) -> dict:
    """Replica de web.py. E exige refutacion sostenida; una aislada pone techo en B."""
    if refuted and (refutation_rate >= REFUTATION_RISK_RATE or refuted >= REFUTATION_RISK_COUNT):
        return {"letter": "E", "label": "Riesgoso o refutado", "grade": "riesgo"}
    if public_index >= 70 and verification_rate >= 60 and not refuted:
        return {"letter": "A", "label": "Evidencia fuerte", "grade": "fuerte"}
    if public_index >= 50 and verified > 0:
        return {"letter": "B", "label": "Evidencia parcial robusta", "grade": "verificable"}
    if public_index >= 35 and verified > 0:
        return {"letter": "C", "label": "Orientativo útil", "grade": "mixto"}
    if verified == 0:
        return {"letter": "D", "label": "Narrativo sin respaldo suficiente", "grade": "orientativo"}
    return {"letter": "C", "label": "Orientativo útil", "grade": "mixto"}


def build_metrics(pm: dict, total: int, verified: int, refuted: int, unknown: int, legacy: bool = False) -> dict:
    """Recalcula solo lo que depende de los veredictos.

    response_quality_score, dimension_coverage_rate, critical_omissions_count y
    omissions_count derivan de los textos de los modelos, que no cambian: se
    reutilizan tal como quedaron en la corrida original.
    """
    vr, ur, rr = pct(verified, total), pct(unknown, total), pct(refuted, total)
    public_index = clamp_score(
        vr * 0.70
        + float(pm.get("response_quality_score") or 0) * 0.25
        + float(pm.get("dimension_coverage_rate") or 0) * 0.20
        - ur * 0.20
        - rr * 1.20
        - min(int(pm.get("critical_omissions_count") or 0), 5) * 4
        - min(int(pm.get("omissions_count") or 0), 8) * 2
    )
    scale = (evidence_scale_legacy(public_index, vr, refuted, verified) if legacy
             else evidence_scale(public_index, vr, refuted, verified, rr))
    out = dict(pm)
    out.update({
        "evidence_grade": scale["grade"],
        "evidence_letter": scale["letter"],
        "evidence_label": scale["label"],
        "public_evidence_index": public_index,
        "verification_rate": vr,
        "unknown_rate": ur,
        "refutation_rate": rr,
        "presentation_sentence": SENTENCES[scale["letter"]],
    })
    return out


def selfcheck() -> int:
    """La formula debe reproducir las letras originales con los conteos originales."""
    ok = bad = 0
    for path in sorted(REPORTS.glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        ver, pm = d.get("verification") or {}, d.get("presentation_metrics") or {}
        total = int(ver.get("total_claims") or 0)
        verified = int(ver.get("verified_claims") or 0)
        refuted = int(ver.get("refuted_claims") or 0)
        unknown = int(ver.get("unknown_claims") or max(total - verified - refuted, 0))
        rebuilt = build_metrics(pm, total, verified, refuted, unknown, legacy=True)
        same_letter = rebuilt["evidence_letter"] == pm.get("evidence_letter")
        same_index = abs(rebuilt["public_evidence_index"] - float(pm.get("public_evidence_index") or 0)) < 0.05
        ok, bad = (ok + 1, bad) if (same_letter and same_index) else (ok, bad + 1)
    print(f"autoverificacion: reproduce {ok}/{ok + bad} reportes originales")
    if bad:
        print("La formula no reproduce los originales: NO recomputar.", file=sys.stderr)
        return 1
    return 0


def revalidate_claim(validator: OfficialSourceValidator, claim: dict) -> dict:
    obj = Claim(
        text=claim.get("claim") or "",
        topic=claim.get("topic") or "",
        value=claim.get("model_value"),
        unit=claim.get("unit"),
        period=claim.get("period"),
        metric=claim.get("metric"),
    )
    result = validator.validate(obj)
    out = dict(claim)
    out.update({
        "verdict": result.verdict,
        "explanation": result.explanation,
        "source": result.source_name,
        "source_url": result.source_url,
        "source_type": result.source_type,
        "confidence": result.confidence,
        "sin_dato_tipo": result.sin_dato_tipo,
        "requires_human_review": result.requires_human_review,
        "expected_value": result.expected_value,
        "verificacion_tipo": classify(
            verdict=result.verdict,
            source_type=result.source_type,
            metric=claim.get("metric"),
            expected_value=result.expected_value,
            observed_value=claim.get("model_value"),
        ),
    })
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if args.check:
        return selfcheck()

    if selfcheck() != 0:
        return 1

    validator = OfficialSourceValidator()
    verdict_before, verdict_after = collections.Counter(), collections.Counter()
    letter_before, letter_after = collections.Counter(), collections.Counter()
    kinds = collections.Counter()
    moves = collections.Counter()
    pending: list[tuple[Path, dict]] = []

    for path in sorted(REPORTS.glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        ver = d.get("verification") or {}
        pm = d.get("presentation_metrics") or {}
        letter_before[pm.get("evidence_letter")] += 1

        total = verified = refuted = unknown = 0
        for model in ver.get("models") or []:
            new_claims = []
            for claim in model.get("claims") or []:
                verdict_before[claim.get("verdict") or "sin_dato"] += 1
                updated = revalidate_claim(validator, claim)
                verdict_after[updated["verdict"]] += 1
                kinds[updated["verificacion_tipo"]] += 1
                total += 1
                if updated["verdict"] == "verificado":
                    verified += 1
                elif updated["verdict"] == "refutado":
                    refuted += 1
                else:
                    unknown += 1
                new_claims.append(updated)
            model["claims"] = new_claims

        ver.update({
            "total_claims": total,
            "verified_claims": verified,
            "refuted_claims": refuted,
            "unknown_claims": unknown,
        })
        d["verification"] = ver
        d["presentation_metrics"] = build_metrics(pm, total, verified, refuted, unknown)
        letter_after[d["presentation_metrics"]["evidence_letter"]] += 1
        if pm.get("evidence_letter") != d["presentation_metrics"]["evidence_letter"]:
            moves[(pm.get("evidence_letter"), d["presentation_metrics"]["evidence_letter"])] += 1
        pending.append((path, d))

    print()
    print("=== veredictos de claims ===")
    for k in ("verificado", "refutado", "sin_dato"):
        print(f"  {k:11} {verdict_before[k]:5} -> {verdict_after[k]:5}")
    print()
    print("=== calificacion de reportes ===")
    for letter in ("A", "B", "C", "D", "E"):
        print(f"  {letter}  {letter_before[letter]:3} -> {letter_after[letter]:3}")
    print()
    print("=== reportes que cambian de letra ===")
    for (a, b), n in moves.most_common():
        print(f"  {a} -> {b}: {n}")
    print()
    print("=== tipo de verificacion (nuevo) ===")
    for k, n in kinds.most_common():
        print(f"  {k}: {n}")

    if args.dry_run:
        print("\n(dry-run: no se escribio nada)")
        return 0

    for path, payload in pending:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nreescritos {len(pending)} reportes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
