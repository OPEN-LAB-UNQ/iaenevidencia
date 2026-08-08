from __future__ import annotations

import argparse
import fnmatch
import sys
import zipfile
from datetime import date
from pathlib import Path


DEFAULT_EXCLUDES = (
    ".git/**",
    ".venv/**",
    ".pytest_cache/**",
    "**/__pycache__/**",
    "**/*.pyc",
    "**/*.pyo",
    "**/*.lock",
    ".env",
    ".env.*",
    "**/.env",
    "**/.env.*",
    "secrets/**",
    "backups/**",
    "data/audit.jsonl",
    "data/verificador.db",
)

HARD_DENY = (
    ".env",
    ".env.",
    "/.env",
    "/secrets/",
    "/backups/",
    "service-account",
    "credential",
    "secret",
)


def normalized(path: Path) -> str:
    value = path.as_posix()
    return value[2:] if value.startswith("./") else value


def is_excluded(rel: str, patterns: tuple[str, ...] = DEFAULT_EXCLUDES) -> bool:
    return any(fnmatch.fnmatch(rel, pattern) for pattern in patterns)


def is_sensitive(rel: str) -> bool:
    lowered = f"/{rel.lower()}"
    return any(token in lowered for token in HARD_DENY)


def iter_export_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = normalized(path.relative_to(root))
        if is_excluded(rel):
            continue
        files.append(path)
    return sorted(files)


def build_zip(root: Path, output: Path) -> tuple[int, int]:
    files = iter_export_files(root)
    blocked = [normalized(path.relative_to(root)) for path in files if is_sensitive(normalized(path.relative_to(root)))]
    if blocked:
        joined = "\n".join(f"- {item}" for item in blocked)
        raise SystemExit(f"Export abortado: archivos sensibles pasaron el filtro:\n{joined}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in files:
            rel = normalized(path.relative_to(root))
            zf.write(path, f"verificador/{rel}")

    return len(files), output.stat().st_size


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Crea un zip limpio de IA en Evidencia sin secretos ni backups.")
    parser.add_argument("--root", default=".", help="Raiz del repo. Default: directorio actual.")
    parser.add_argument(
        "--output",
        default=f"/tmp/ia-en-evidencia-programa-limpio-{date.today().isoformat()}.zip",
        help="Ruta del zip de salida.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    root = Path(args.root).resolve()
    output = Path(args.output).resolve()
    count, size = build_zip(root, output)
    print(f"Export limpio creado: {output}")
    print(f"Archivos incluidos: {count}")
    print(f"Bytes: {size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

