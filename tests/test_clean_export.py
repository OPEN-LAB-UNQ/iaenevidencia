from pathlib import Path

from scripts.create_clean_export import iter_export_files


def test_clean_export_excludes_secrets_env_backups_and_runtime_noise(tmp_path):
    keep = tmp_path / "verificador" / "web.py"
    keep.parent.mkdir(parents=True)
    keep.write_text("print('ok')\n", encoding="utf-8")

    excluded_files = [
        tmp_path / ".env",
        tmp_path / ".env.example.local",
        tmp_path / "secrets" / "google-vertex-service-account.json",
        tmp_path / "backups" / ".env.bak-codex",
        tmp_path / "data" / "audit.jsonl",
        tmp_path / "data" / "verificador.db",
        tmp_path / "data" / "alert_runner.lock",
        tmp_path / "verificador" / "__pycache__" / "web.cpython-39.pyc",
    ]
    for path in excluded_files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("secret-ish", encoding="utf-8")

    included = {Path(path).relative_to(tmp_path).as_posix() for path in iter_export_files(tmp_path)}

    assert included == {"verificador/web.py"}
