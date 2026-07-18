from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4


path = Path("/home/verificador/data/alerts.json")
path.parent.mkdir(parents=True, exist_ok=True)
try:
    alerts = json.loads(path.read_text(encoding="utf-8"))
except Exception:
    alerts = []
if not isinstance(alerts, list):
    alerts = []

topic = "IA en recursos humanos y gestion de personas en el trabajo"
if not any((item.get("topic") or "").strip().lower() == topic.lower() for item in alerts if isinstance(item, dict)):
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    alerts.append(
        {
            "id": uuid4().hex,
            "topic": topic,
            "frequency": "cada_72h",
            "ethical_lens": "derechos_dignidad",
            "expected_sources": (
                "OIT, Ley 20.744, InfoLEG, AAIP, Ley 25.326, Ley 27.699, Convenio 108+, "
                "organismos laborales, convenios colectivos, participacion sindical, jurisprudencia "
                "y politicas internas de gestion de personas"
            ),
            "created_at": now,
            "started_at": now,
        }
    )

path.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")
print(len(alerts))
