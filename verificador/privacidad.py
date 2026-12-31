"""Registros con datos mínimos, borrado a los 30 días y avisos de IA y privacidad."""
from __future__ import annotations

import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

RETENTION_DAYS = 30
SUMMARY_NAME = "registros_resumen.json"


def truncate_ip(ip: str) -> str:
    try:
        address = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return ""
    prefix = 24 if address.version == 4 else 48
    return str(ipaddress.ip_network(f"{address}/{prefix}", strict=False).network_address)


def ip_code(ip: str, secret: str, day: str | None = None) -> str:
    """Código derivado de la IP que cambia cada día (sirve para el límite de análisis)."""
    day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return hmac.new(secret.encode(), f"{day}|{ip}".encode(), hashlib.sha256).hexdigest()[:16]


def parse_lines(lines):
    for line in lines:
        try:
            record = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(record, dict):
            yield record


def automated_ids_from(records, is_crawler) -> set[str]:
    ids = set()
    for record in records:
        if record.get("event") != "analysis.completed":
            continue
        payload = record.get("payload") or {}
        automated = payload.get("client") == "automatico" or is_crawler(payload.get("user_agent", ""))
        if payload.get("report_id") and automated:
            ids.add(str(payload["report_id"]))
    return ids


def downloads_from(records, counts: dict | None = None) -> dict:
    counts = {} if counts is None else counts
    for record in records:
        if record.get("event") != "report.downloaded":
            continue
        payload = record.get("payload") or {}
        report_id, fmt = payload.get("report_id"), payload.get("format")
        if not report_id:
            continue
        bucket = counts.setdefault(report_id, {"total": 0, "pdf": 0, "json": 0})
        bucket["total"] += 1
        if fmt in {"pdf", "json"}:
            bucket[fmt] += 1
    return counts


def load_summary(data_dir: Path) -> dict:
    path = Path(data_dir) / SUMMARY_NAME
    if not path.exists():
        return {"automatizados": [], "descargas": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _is_old(line: str, cutoff: datetime) -> bool:
    try:
        ts = datetime.fromisoformat(str(json.loads(line).get("ts", "")).replace("Z", "+00:00"))
        return ts < cutoff
    except (ValueError, TypeError, AttributeError):
        return False


def purge(data_dir: Path, is_crawler, now: datetime | None = None) -> dict:
    """Borra líneas de más de 30 días; antes guarda el resumen sin datos personales."""
    data_dir = Path(data_dir)
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=RETENTION_DAYS)
    removed = {}
    for name in ("audit.jsonl", "superbitacora.jsonl"):
        path = data_dir / name
        if not path.exists():
            continue
        with path.open("r+", encoding="utf-8", errors="surrogateescape", newline="") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            lines = fh.read().split("\n")
            old = [line for line in lines if line and _is_old(line, cutoff)]
            if old and name == "superbitacora.jsonl":
                summary = load_summary(data_dir)
                records = list(parse_lines(old))
                summary["automatizados"] = sorted(set(summary["automatizados"]) | automated_ids_from(records, is_crawler))
                summary["descargas"] = downloads_from(records, summary["descargas"])
                summary["actualizado"] = datetime.now(timezone.utc).isoformat()
                temp = data_dir / (SUMMARY_NAME + ".tmp")
                temp.write_text(json.dumps(summary, ensure_ascii=False, sort_keys=True), encoding="utf-8")
                os.replace(temp, data_dir / SUMMARY_NAME)
                assert load_summary(data_dir) == summary
            if old:
                drop = set(old)
                fh.seek(0)
                fh.write("\n".join(line for line in lines if line not in drop))
                fh.truncate()
            removed[name] = len(old)
    return removed


def ai_notice() -> str:
    hosting = escape(os.getenv("IAEV_HOSTING_PROVIDER") or "[PROVEEDOR DE ALOJAMIENTO]")
    return (
        '<p class="model-meta">IA en Evidencia usa inteligencia artificial y puede equivocarse. La decisión final es '
        "de una persona. Lo que escribís puede enviarse a proveedores externos de IA: OpenAI, Anthropic, Google y "
        "DeepSeek, además de un modelo Llama en un servidor que administra el proyecto, alquilado a "
        f"{hosting}. No cargues datos personales, de salud ni información reservada. "
        '<a href="/privacidad">Aviso de privacidad</a>.</p>'
    )


def privacy_body() -> str:
    hosting = escape(os.getenv("IAEV_HOSTING_PROVIDER") or "[PROVEEDOR DE ALOJAMIENTO]")
    responsible = escape(os.getenv("IAEV_PRIVACY_RESPONSIBLE") or "[RESPONSABLE DEL TRATAMIENTO]").rstrip(".")
    email = (os.getenv("IAEV_CONTACT_EMAIL") or "").strip()
    if email:
        contact = f'<a href="mailto:{escape(email)}">{escape(email)}</a>'
        where = "al correo de arriba"
    elif os.getenv("IAEV_PRIVACY_CONTACT_PAGE") == "1":
        contact = 'en los correos de la página <a href="/contacto">Contacto</a>'
        where = "a esos correos"
    else:
        contact = "[CORREO DE CONTACTO]"
        where = "al correo de arriba"
    items = [
        ("Qué guardamos", "fecha y hora, páginas visitadas, botones usados, tu dirección IP recortada, un código derivado de ella que cambia cada día, si la visita es de una persona o un programa automático, una cookie de sesión por 30 días y lo que escribís."),
        ("Para qué", "controlar el funcionamiento, limitar la cantidad de análisis y no contar visitas automáticas."),
        ("Lo que escribís", "pasa a formar parte de un reporte que puede ver cualquiera que tenga la clave, y se conserva sin plazo como material de investigación."),
        ("A quién se envía", f"a OpenAI, Anthropic, Google y DeepSeek, y a un modelo Llama en un servidor que administra el proyecto. El sitio y ese modelo están en servidores alquilados a {hosting}. Algunos proveedores pueden procesar los datos fuera de Argentina."),
        ("Cuánto tiempo", "los registros, 30 días, más hasta 14 días en copias de seguridad. El registro de errores del servidor conserva la dirección IP completa durante 10 días, por seguridad."),
        ("Tus pedidos", f"podés pedir ver, corregir o borrar tus datos escribiendo {where}."),
    ]
    rows = "".join(f"<p><strong>{title}:</strong> {text}</p>" for title, text in items)
    return (
        '<section class="panel"><h1>Aviso de privacidad</h1>'
        f"<p>Responsable del tratamiento de los datos: {responsible}. Consultas: {contact}.</p>"
        f"{rows}<p>No cargues datos personales, de salud ni información reservada.</p></section>"
    )
