#!/usr/bin/env python3
"""Guarda e inspector seguro de migraciones Alembic para AgroChaco.

Evita ejecutar ``alembic upgrade head`` directamente sobre una base histórica
con simulaciones sin propietario (``usuario_id IS NULL`` o columna ausente),
lo cual fallaría en ``011_usuario_id_not_null``.

Modos de uso:
  python /opt/agrochaco/deploy/migrate_guard.py            # Modo seguro para servicio migrate
  python /opt/agrochaco/deploy/migrate_guard.py --inspect  # Solo diagnóstico JSON (sin cambios)
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text


REV_STAGE_NULLABLE = "010_simulaciones_usuario_id"
REV_STAGE_NOT_NULL = "011_usuario_id_not_null"
REV_STAGE_CATALOGS = "012_catalogos_agricolas"


def _resolve_backend_dir() -> Path:
    candidates = [
        Path("/app/backend"),
        Path(__file__).resolve().parents[2] / "backend",
    ]
    for candidate in candidates:
        if (candidate / "alembic.ini").is_file():
            return candidate
    raise RuntimeError("No se encontró backend/alembic.ini en el entorno.")


def _normalize_db_url(raw_url: str | None) -> str | None:
    if not raw_url:
        return raw_url
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw_url[len("postgresql://") :]
    return raw_url


def _get_alembic_lineage(backend_dir: Path) -> tuple[str, list[str]]:
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("version_locations", str(backend_dir / "alembic" / "versions"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    if len(heads) != 1:
        raise RuntimeError(f"Se esperaba una única cabeza Alembic, encontradas: {heads}")
    head = heads[0]
    # walk_revisions va desde head hasta base; invertimos para tener base -> head.
    ordered = [rev.revision for rev in reversed(list(script.walk_revisions("base", head)))]
    return head, ordered


def inspect_database(backend_dir: Path, database_url: str) -> dict[str, object]:
    head_rev, lineage = _get_alembic_lineage(backend_dir)
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            inspector = inspect(conn)
            tables = set(inspector.get_table_names())

            current_rev: str | None = None
            if "alembic_version" in tables:
                current_rev = conn.execute(
                    text("SELECT version_num FROM alembic_version LIMIT 1")
                ).scalar_one_or_none()

            has_simulaciones = "simulaciones" in tables
            has_usuarios = "usuarios" in tables
            has_usuario_id = False
            total_sims = 0
            null_sims = 0
            active_jobs = 0

            if has_simulaciones:
                sim_cols = {col["name"] for col in inspector.get_columns("simulaciones")}
                has_usuario_id = "usuario_id" in sim_cols
                total_sims = int(
                    conn.execute(text("SELECT COUNT(*) FROM simulaciones")).scalar_one()
                )
                if has_usuario_id:
                    null_sims = int(
                        conn.execute(
                            text("SELECT COUNT(*) FROM simulaciones WHERE usuario_id IS NULL")
                        ).scalar_one()
                    )

            if "simulation_jobs" in tables:
                active_jobs = int(
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM simulation_jobs "
                            "WHERE status IN ('queued', 'running')"
                        )
                    ).scalar_one()
                )
    finally:
        engine.dispose()

    def _index_of(rev: str | None) -> int:
        if rev is None or rev not in lineage:
            return -1
        return lineage.index(rev)

    unknown_revision = current_rev is not None and current_rev not in lineage
    cur_idx = _index_of(current_rev)
    stage_010_idx = _index_of(REV_STAGE_NULLABLE)
    stage_011_idx = _index_of(REV_STAGE_NOT_NULL)
    stage_012_idx = _index_of(REV_STAGE_CATALOGS)

    needs_historical_assignment = bool(
        has_simulaciones
        and total_sims > 0
        and (not has_usuario_id or null_sims > 0)
    )

    return {
        "current_revision": current_rev,
        "head_revision": head_rev,
        "at_head": current_rev == head_rev,
        "unknown_revision": unknown_revision,
        "has_simulaciones": has_simulaciones,
        "has_usuarios": has_usuarios,
        "has_usuario_id": has_usuario_id,
        "total_simulations": total_sims,
        "null_owner_simulations": null_sims,
        "active_jobs": active_jobs,
        "needs_historical_assignment": needs_historical_assignment,
        "before_010": (not unknown_revision) and stage_010_idx >= 0 and cur_idx < stage_010_idx,
        "before_011": (not unknown_revision) and stage_011_idx >= 0 and cur_idx < stage_011_idx,
        "at_or_past_011": (not unknown_revision) and stage_011_idx >= 0 and cur_idx >= stage_011_idx,
        "at_or_past_012": (not unknown_revision) and stage_012_idx >= 0 and cur_idx >= stage_012_idx,
        "lineage": lineage,
    }


def _run_alembic_upgrade(backend_dir: Path, target: str) -> int:
    proc = subprocess.run(
        ["alembic", "upgrade", target],
        cwd=str(backend_dir),
        check=False,
    )
    return int(proc.returncode)


def _run_seed_catalogs(backend_dir: Path) -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "app.db.seed_catalogs"],
        cwd=str(backend_dir),
        check=False,
    )
    return int(proc.returncode)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guarda segura de migraciones AgroChaco.")
    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Muestra el estado de migración en JSON sin aplicar cambios.",
    )
    args = parser.parse_args(argv)

    database_url = _normalize_db_url(os.getenv("DATABASE_URL"))
    if not database_url:
        print("[migrate-guard] ERROR: DATABASE_URL no está configurada.", file=sys.stderr)
        return 1

    backend_dir = _resolve_backend_dir()
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    status = inspect_database(backend_dir, database_url)

    if args.inspect:
        print(json.dumps(status, indent=2))
        return 0

    current = status["current_revision"]
    head = status["head_revision"]

    if status["unknown_revision"]:
        print(
            f"[migrate-guard] ERROR: la revisión actual '{current}' no pertenece al historial Alembic conocido.",
            file=sys.stderr,
        )
        return 1

    if status["at_head"]:
        print(f"[migrate-guard] Esquema ya actualizado en head ({head}). Verificando catálogos...")
        if status.get("at_or_past_012"):
            return _run_seed_catalogs(backend_dir)
        return 0

    if status["needs_historical_assignment"]:
        print(
            "[migrate-guard] BLOQUEO PREVENTIVO: se detectaron "
            f"{status['total_simulations']} simulaciones existentes "
            f"(sin usuario_id asignado: {status['null_owner_simulations'] if status['has_usuario_id'] else status['total_simulations']}) "
            f"en la revisión actual '{current}'.\n"
            "No se ejecutará 'alembic upgrade head' directamente para evitar fallos en 011_usuario_id_not_null.\n"
            "Ejecute el procedimiento por etapas (respaldo -> 010 -> seed_auth -> "
            "assign_historical_simulations -> 011/head) mediante:\n"
            "  ./scripts/deploy/migrate.sh   (Linux)\n"
            "  .\\scripts\\deploy\\migrate.ps1 (Windows)",
            file=sys.stderr,
        )
        return 2

    print(
        f"[migrate-guard] Base verificada sin simulaciones huérfanas "
        f"(revisión actual={current}, objetivo={head}). Aplicando 'alembic upgrade head'..."
    )
    rc = _run_alembic_upgrade(backend_dir, "head")
    if rc != 0:
        return rc
    print("[migrate-guard] Ejecutando carga inicial idempotente de catálogos agrícolas...")
    return _run_seed_catalogs(backend_dir)


if __name__ == "__main__":
    raise SystemExit(main())
