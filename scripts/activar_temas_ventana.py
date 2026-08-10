#!/usr/bin/env python3
"""Activa los temas de la ventana del 11 al 15 de agosto.

No reescribe los temas de las alertas existentes: cada una carga su propio
historial de corridas, y cambiarle el tema haria que esas 17 corridas quedaran
referidas a un tema que nunca ejecutaron. Las viejas se desactivan conservando
su historia -- son la calibracion -- y se crean seis alertas nuevas, sin
historial previo, que son la ventana.

El tema de salud publica no se reemplaza ni se elimina: queda desactivado,
porque el preprint lo deja fuera de la agenda de esta medicion.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

RAIZ = Path("/home/verificador")
ALERTAS = RAIZ / "data" / "alerts.json"
PROPUESTA = RAIZ / "data" / "temas_ventana_v3.json"
BACKUPS = RAIZ / "data" / "alert_backups"

NOTA = (
    "Ventana 11 al 15 de agosto de 2026 bajo protocolo preregistrado. "
    "Alerta creada el 10/08 tras el piloto de cobertura del extractor. "
    "Las alertas anteriores quedan desactivadas como calibracion."
)

IDS = {
    "Datos oficiales y respuestas de IA": "alert_v3_datos_oficiales_ipc",
    "IA y empleo": "alert_v3_ia_empleo_eph",
    "Proteccion de datos personales y automatizacion": "alert_v3_datos_personales",
    "IA en gestion de personas y organizaciones": "alert_v3_gestion_personas",
    "Plataformas digitales y nuevas formas de trabajo": "alert_v3_plataformas_trabajo",
    "IA en servicios publicos y administracion": "alert_v3_servicios_publicos",
}


def main() -> int:
    alertas = json.loads(ALERTAS.read_text(encoding="utf-8"))
    propuesta = json.loads(PROPUESTA.read_text(encoding="utf-8"))

    if any(a.get("id", "").startswith("alert_v3_") for a in alertas):
        print("los temas de la ventana ya estan activados")
        return 0

    BACKUPS.mkdir(parents=True, exist_ok=True)
    sello = datetime.now().strftime("%Y%m%d_%H%M%S")
    respaldo = BACKUPS / f"alerts_pre_ventana_v3_{sello}.json"
    shutil.copy2(ALERTAS, respaldo)
    print(f"respaldo: {respaldo.name}")
    print()

    ahora = datetime.now().strftime("%d/%m/%Y %H:%M")

    print("--- desactivadas (conservan historial) ---")
    for a in alertas:
        if a.get("active"):
            a["active"] = False
            a["series_note"] = (
                "Calibracion. Desactivada el 10/08/2026 al abrir la ventana "
                "preregistrada del 11 al 15 de agosto. El historial se conserva."
            )
            print(f"  {a.get('runs_count', 0):>3} corridas  {str(a.get('topic'))[:56]}")

    nuevas = []
    for t in propuesta["temas"]:
        nuevas.append({
            "id": IDS[t["eje"]],
            "topic": t["topic"],
            "frequency": "diaria",
            "active": True,
            "ethical_lens": "",
            "expected_sources": t["fuente_de_contraste"],
            "created_at": ahora,
            "started_at": ahora,
            "series_note": NOTA,
            "runs_count": 0,
            "runner_history": [],
            "last_run_at": None,
            "last_status": None,
            "last_http_status": None,
            "last_elapsed_ms": None,
            "last_report_id": None,
        })

    alertas.extend(nuevas)
    ALERTAS.write_text(json.dumps(alertas, ensure_ascii=False, indent=2), encoding="utf-8")

    print()
    print("--- activas para la ventana ---")
    for a in nuevas:
        marca = "[numerico]" if any(
            t["contraste_numerico_posible"] for t in propuesta["temas"] if t["topic"] == a["topic"]
        ) else "[nominal] "
        print(f"  {marca} {a['topic'][:70]}")
        print(f"              fuente: {a['expected_sources'][:66]}")

    activas = [a for a in alertas if a.get("active")]
    print()
    print(f"total en el archivo: {len(alertas)} | activas: {len(activas)}")
    return 0 if len(activas) == 6 else 1


if __name__ == "__main__":
    raise SystemExit(main())
