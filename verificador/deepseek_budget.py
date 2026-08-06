from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows/local fallback.
    fcntl = None


def _float_env(name: str, default: str) -> float:
    raw = os.getenv(name, default)
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return float(default)


@dataclass(frozen=True)
class DeepSeekBudget:
    monthly_budget_usd: float
    call_reserve_usd: float
    input_price_per_1m_usd: float
    output_price_per_1m_usd: float
    usage_dir: Path

    @classmethod
    def from_env(cls) -> "DeepSeekBudget":
        return cls(
            monthly_budget_usd=_float_env("DEEPSEEK_MONTHLY_BUDGET_USD", "20"),
            call_reserve_usd=_float_env("DEEPSEEK_CALL_RESERVE_USD", "0.25"),
            input_price_per_1m_usd=_float_env("DEEPSEEK_INPUT_PRICE_PER_1M_USD", "0.05"),
            output_price_per_1m_usd=_float_env("DEEPSEEK_OUTPUT_PRICE_PER_1M_USD", "0.40"),
            usage_dir=Path(os.getenv("DEEPSEEK_USAGE_DIR", "data")),
        )

    @property
    def enabled(self) -> bool:
        return self.monthly_budget_usd > 0

    def usage_path(self, now: datetime | None = None) -> Path:
        current = now or datetime.now()
        return self.usage_dir / f"deepseek_usage_{current:%Y-%m}.json"

    def _read_usage(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            return self._empty_usage(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return self._empty_usage(path)
        if not isinstance(data, dict):
            return self._empty_usage(path)
        data.setdefault("estimated_spend_usd", 0.0)
        data.setdefault("calls", 0)
        data.setdefault("blocked_calls", 0)
        data.setdefault("input_tokens", 0)
        data.setdefault("output_tokens", 0)
        data.setdefault("events", [])
        return data

    def _empty_usage(self, path: Path) -> dict[str, Any]:
        return {
            "month": path.stem.rsplit("_", 1)[-1],
            "estimated_spend_usd": 0.0,
            "calls": 0,
            "blocked_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "events": [],
        }

    def can_call(self) -> tuple[bool, dict[str, Any]]:
        if not self.enabled:
            return True, {"budget_enabled": False}
        path = self.usage_path()
        usage = self._read_usage(path)
        current_spend = float(usage.get("estimated_spend_usd") or 0.0)
        projected = current_spend + self.call_reserve_usd
        allowed = projected <= self.monthly_budget_usd
        return allowed, {
            "budget_enabled": True,
            "budget_path": str(path),
            "monthly_budget_usd": self.monthly_budget_usd,
            "call_reserve_usd": self.call_reserve_usd,
            "estimated_spend_usd": current_spend,
            "projected_spend_usd": projected,
        }

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens / 1_000_000 * self.input_price_per_1m_usd
            + output_tokens / 1_000_000 * self.output_price_per_1m_usd
        )

    def record_call(self, *, input_tokens: int, output_tokens: int, response_id: str = "") -> dict[str, Any]:
        if not self.enabled:
            return {"budget_enabled": False}
        cost = self.estimate_cost(input_tokens, output_tokens)
        event = {
            "ts": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "type": "call",
            "response_id": response_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost_usd": round(cost, 8),
        }
        return self._update_usage(event, cost, blocked=False)

    def record_unmetered_call(self, response_id: str = "") -> dict[str, Any]:
        if not self.enabled:
            return {"budget_enabled": False}
        event = {
            "ts": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "type": "call_unmetered",
            "response_id": response_id,
            "estimated_cost_usd": self.call_reserve_usd,
            "note": "DeepSeek response did not expose token usage; charged preventive reserve.",
        }
        return self._update_usage(event, self.call_reserve_usd, blocked=False)

    def record_blocked_call(self, reason: str) -> dict[str, Any]:
        if not self.enabled:
            return {"budget_enabled": False}
        event = {
            "ts": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "type": "blocked",
            "reason": reason,
            "reserved_cost_usd": self.call_reserve_usd,
        }
        return self._update_usage(event, 0.0, blocked=True)

    def _update_usage(self, event: dict[str, Any], cost: float, *, blocked: bool) -> dict[str, Any]:
        path = self.usage_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = path.with_suffix(path.suffix + ".lock")
        with lock_path.open("a+", encoding="utf-8") as lock:
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            usage = self._read_usage(path)
            if blocked:
                usage["blocked_calls"] = int(usage.get("blocked_calls") or 0) + 1
            else:
                usage["calls"] = int(usage.get("calls") or 0) + 1
                usage["input_tokens"] = int(usage.get("input_tokens") or 0) + int(event.get("input_tokens") or 0)
                usage["output_tokens"] = int(usage.get("output_tokens") or 0) + int(event.get("output_tokens") or 0)
                usage["estimated_spend_usd"] = round(float(usage.get("estimated_spend_usd") or 0.0) + cost, 8)
            events = usage.setdefault("events", [])
            if isinstance(events, list):
                events.insert(0, event)
                del events[50:]
            tmp_path = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
            tmp_path.write_text(json.dumps(usage, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp_path, path)
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            usage["budget_path"] = str(path)
            usage["monthly_budget_usd"] = self.monthly_budget_usd
            return usage