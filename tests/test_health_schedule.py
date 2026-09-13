from __future__ import annotations

from datetime import date

from verificador.web import alert_schedule_is_healthy


WINDOW_START = date(2026, 8, 21)
WINDOW_END = date(2026, 8, 27)


def _healthy(**overrides):
    values = {
        "active_alerts": 6,
        "required_alerts": 6,
        "today": date(2026, 8, 24),
        "window_start": WINDOW_START,
        "window_end": WINDOW_END,
        "completed_days": 4,
        "expected_days": 7,
        "partial_days": 0,
    }
    values.update(overrides)
    return alert_schedule_is_healthy(**values)


def test_active_window_requires_all_alerts():
    assert _healthy(active_alerts=6) is True
    assert _healthy(active_alerts=5) is False


def test_closed_complete_window_requires_archived_alerts():
    assert _healthy(
        today=date(2026, 9, 13),
        active_alerts=0,
        completed_days=7,
    ) is True


def test_closed_incomplete_window_is_unhealthy():
    assert _healthy(
        today=date(2026, 9, 13),
        active_alerts=0,
        completed_days=6,
    ) is False


def test_closed_window_with_active_alerts_is_unhealthy():
    assert _healthy(
        today=date(2026, 9, 13),
        active_alerts=1,
        completed_days=7,
    ) is False
