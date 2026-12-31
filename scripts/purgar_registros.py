#!/usr/bin/env python3
"""Borra registros de visitas de más de 30 días (ver verificador/privacidad.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from verificador.privacidad import purge  # noqa: E402

BOTS = ("bot", "crawl", "spider", "scan", "slurp", "wget", "curl", "python-requests",
        "internetmeasurement", "palo alto", "xpanse", "leakix")

if __name__ == "__main__":
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data"
    print("lineas borradas:", purge(data, lambda ua: any(t in (ua or "").lower() for t in BOTS)))
