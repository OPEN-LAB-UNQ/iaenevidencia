from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


FREQUENCIES = {
    "diaria": timedelta(days=1),
    "cada_48h": timedelta(hours=48),
    "cada_72h": timedelta(hours=72),
    "semanal": timedelta(days=7),
    "quincenal": timedelta(days=15),
    "mensual": timedelta(days=30),
}


def now_local() -> datetime:
    return datetime.now().replace(microsecond=0)


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(raw[:19], fmt)
        except ValueError:
            continue
    return None


def should_run(alert: dict, current: datetime) -> bool:
    if alert.get("active") is False:
        return False
    frequency = alert.get("frequency") or "manual"
    if frequency == "manual":
        return False
    interval = FREQUENCIES.get(frequency)
    if interval is None:
        return False
    if alert.get("last_status") in {"error", "sin_reporte"}:
        return True
    last = parse_datetime(alert.get("last_run_at"))
    if last is None:
        return True
    return current - last >= interval


def load_alerts(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def write_alerts(path: Path, alerts: list[dict]) -> None:
    # Escritura atomica: alerts.json lo escriben tambien los requests web
    # (crear alerta), asi que un write_text plano corre el riesgo de que
    # ambos procesos se pisen en la misma ventana. tmp + os.replace hace
    # que cada escritura sea una operacion atomica a nivel de filesystem.
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    tmp_path.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)


def log_event(log_path: Path, event: str, payload: dict) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "event": event,
        "payload": payload,
    }
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def env_flag(name: str, default: str = "1") -> bool:
    value = os.environ.get(name, default)
    return str(value).strip().lower() not in {"0", "false", "no", "off"}


def refresh_postgres(root: Path, log_path: Path) -> bool:
    script = root / "scripts" / "refresh_postgres.sh"
    if not script.exists():
        log_event(log_path, "alert_runner.postgres_refresh_skipped", {
            "reason": "missing_script",
            "path": str(script),
        })
        return False
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            [str(script)],
            cwd=str(root),
            text=True,
            capture_output=True,
            timeout=180,
        )
    except Exception as exc:
        log_event(log_path, "alert_runner.postgres_refresh_failed", {"error": repr(exc)})
        return False
    payload = {
        "returncode": proc.returncode,
        "elapsed_ms": int((time.perf_counter() - start) * 1000),
        "stdout_tail": (proc.stdout or "")[-1200:],
        "stderr_tail": (proc.stderr or "")[-1200:],
    }
    if proc.returncode == 0:
        log_event(log_path, "alert_runner.postgres_refreshed", payload)
        return True
    log_event(log_path, "alert_runner.postgres_refresh_failed", payload)
    return False


def run_alert(base_url: str, alert: dict, timeout: int) -> dict:
    params = {"tema": alert.get("topic") or "", "auto": "1"}
    if alert.get("ethical_lens"):
        params["enfoque"] = alert["ethical_lens"]
    url = base_url.rstrip("/") + "/analizar?" + urlencode(params)
    req = Request(
        url,
        headers={
            "User-Agent": "IAEvidenciaAlertRunner/1.0 human-supervised",
            "Accept": "text/html",
        },
    )
    start = time.perf_counter()
    with urlopen(req, timeout=timeout) as response:
        html = response.read().decode("utf-8", errors="ignore")
        status = response.status
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    match = re.search(r"/reportes/([a-f0-9]{32})", html)
    report_id = match.group(1) if match else None
    return {
        "http_status": status,
        "elapsed_ms": elapsed_ms,
        "report_id": report_id,
        "ok": status == 200 and bool(report_id),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run due IA en Evidencia alerts.")
    parser.add_argument("--root", default=os.environ.get("IA_EVIDENCIA_ROOT", "/home/verificador"))
    parser.add_argument("--base-url", default=os.environ.get("ALERT_RUNNER_BASE_URL", "http://127.0.0.1:6120"))
    parser.add_argument("--max", type=int, default=int(os.environ.get("ALERT_RUNNER_MAX", "2")))
    parser.add_argument("--timeout", type=int, default=int(os.environ.get("ALERT_RUNNER_TIMEOUT", "240")))
    parser.add_argument("--sleep", type=int, default=int(os.environ.get("ALERT_RUNNER_SLEEP", "8")))
    parser.add_argument("--force", action="store_true", help="Run alerts even if their interval is not due.")
    parser.add_argument("--refresh-postgres", action=argparse.BooleanOptionalAction, default=env_flag("ALERT_RUNNER_REFRESH_POSTGRES", "1"), help="Refresh the PostgreSQL evidence base after a non-empty batch.")
    args = parser.parse_args()

    root = Path(args.root)
    alerts_path = root / "data" / "alerts.json"
    log_path = root / "data" / "alert_runner.jsonl"
    alerts = load_alerts(alerts_path)
    current = now_local()
    due_indexes = [
        idx for idx, alert in enumerate(alerts)
        if (
            isinstance(alert, dict)
            and alert.get("active") is not False
            and (args.force or should_run(alert, current))
        )
    ]
    selected = due_indexes[: max(args.max, 0)]
    log_event(log_path, "alert_runner.started", {
        "alerts_total": len(alerts),
        "due": len(due_indexes),
        "selected": len(selected),
        "max": args.max,
        "force": args.force,
    })

    for position, idx in enumerate(selected):
        alert = alerts[idx]
        topic = alert.get("topic") or ""
        try:
            result = run_alert(args.base_url, alert, args.timeout)
            stamp = now_local().isoformat()
            alert["last_run_at"] = stamp
            alert["last_status"] = "ok" if result["ok"] else "sin_reporte"
            alert["last_http_status"] = result["http_status"]
            alert["last_elapsed_ms"] = result["elapsed_ms"]
            if result["ok"]:
                # Limpiar un last_error de una corrida anterior fallida --
                # sin esto, un exito posterior deja el status en "ok" pero
                # el mensaje de error viejo sigue mostrandose en el panel.
                alert.pop("last_error", None)
            else:
                alert["last_error"] = "La medicion no produjo un reporte exportable."
            if result.get("report_id"):
                alert["last_report_id"] = result["report_id"]
            alert["runs_count"] = int(alert.get("runs_count") or 0) + 1
            history = alert.setdefault("runner_history", [])
            if isinstance(history, list):
                history.insert(0, {
                    "at": stamp,
                    "status": alert["last_status"],
                    "report_id": result.get("report_id"),
                    "elapsed_ms": result["elapsed_ms"],
                })
                del history[10:]
            log_event(log_path, "alert_runner.alert_completed", {
                "alert_id": alert.get("id"),
                "topic": topic,
                **result,
            })
        except Exception as exc:
            stamp = now_local().isoformat()
            alert["last_run_at"] = stamp
            alert["last_status"] = "error"
            alert["last_error"] = repr(exc)
            alert["runs_count"] = int(alert.get("runs_count") or 0) + 1
            log_event(log_path, "alert_runner.alert_failed", {
                "alert_id": alert.get("id"),
                "topic": topic,
                "error": repr(exc),
            })
        write_alerts(alerts_path, alerts)
        if position < len(selected) - 1:
            time.sleep(max(args.sleep, 0))

    postgres_refreshed = False
    if selected and args.refresh_postgres:
        postgres_refreshed = refresh_postgres(root, log_path)
    log_event(log_path, "alert_runner.finished", {"ran": len(selected), "postgres_refreshed": postgres_refreshed})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
