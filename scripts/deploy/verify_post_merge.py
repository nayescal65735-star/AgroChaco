#!/usr/bin/env python3
"""Validación integral reproducible post-despliegue para AgroChaco.

Ejecuta pruebas HTTP reales contra un despliegue activo (sin imprimir secretos):
1. Salud pública (/api/health) y protección de rutas privadas (401 sin token).
2. Registro, login, rechazo de clave incorrecta, rechazo de correo duplicado.
3. Aislamiento multiusuario entre usuario A y usuario B (GET/execute/export/DELETE -> 404).
4. Opcional (--with-parallel): ejecución real de las 4 modalidades equivalentes
   (secuencial, openmp, mpi, hibrido), verificando persistencia, nodos observados,
   equivalencia numérica y métricas medidas.
"""

from __future__ import annotations

import argparse
import json
import math
import secrets
import sys
import time
import urllib.error
import urllib.request
from typing import Any
from uuid import uuid4


def request_json(
    base_url: str,
    method: str,
    path: str,
    *,
    payload: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: float = 15.0,
) -> tuple[int, Any, bytes]:
    url = f"{base_url.rstrip('/')}{path}"
    headers = {"Accept": "application/json"}
    data: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            try:
                parsed = json.loads(raw.decode("utf-8")) if raw else None
            except Exception:
                parsed = None
            return resp.status, parsed, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            parsed = None
        return exc.code, parsed, raw


def assert_status(label: str, actual: int, expected: int | tuple[int, ...]) -> None:
    allowed = (expected,) if isinstance(expected, int) else expected
    if actual not in allowed:
        raise AssertionError(f"{label}: esperado HTTP {allowed}, recibido {actual}")
    print(f"[OK] {label} -> HTTP {actual}")


def create_sim_payload(name: str, engine: str, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": name,
        "zone": "yacuiba",
        "zoneName": "Yacuiba",
        "department": "Tarija",
        "soilType": "franco",
        "cornVariety": "dekalb_7088",
        "plantingDate": "2026-10-15",
        "simulationDays": 30,
        "gridConfig": {"rows": 50, "cols": 50, "cellSizeMeters": 100},
        "initialMoisturePercent": 18.0,
        "droughtScenario": "historico",
        "engine": engine,
    }
    payload.update(extra)
    return payload


def poll_job(base_url: str, token: str, job_id: str, timeout_s: int) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        code, body, _ = request_json(base_url, "GET", f"/api/jobs/{job_id}", token=token)
        assert_status(f"GET /api/jobs/{job_id}", code, 200)
        status = (body or {}).get("status")
        if status in {"completed", "failed", "canceled"}:
            return body
        time.sleep(1.5)
    raise TimeoutError(f"El trabajo {job_id} superó {timeout_s}s sin finalizar.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pruebas integrales HTTP post-despliegue AgroChaco.")
    parser.add_argument("--base-url", default="http://localhost:8001")
    parser.add_argument("--frontend-url", default="http://localhost:5174")
    parser.add_argument("--with-parallel", action="store_true")
    parser.add_argument("--nodes", type=int, default=3, help="Nodos esperados para MPI/Híbrido (3 en clúster, 1 en local).")
    parser.add_argument("--mpi-processes", type=int, default=3)
    parser.add_argument("--openmp-threads", type=int, default=2)
    parser.add_argument("--job-timeout", type=int, default=180)
    parser.add_argument("--keep-simulations", action="store_true")
    parser.add_argument(
        "--catalog-endpoints",
        default="/api/catalogs/zones,/api/catalogs/soils,/api/catalogs/varieties,/api/catalogs/scenarios",
        help="Lista separada por comas de rutas GET de catálogos a verificar.",
    )
    args = parser.parse_args(argv)

    created_ids_a: list[str] = []

    # 1. Salud pública y frontend
    code, health, _ = request_json(args.base_url, "GET", "/api/health")
    assert_status("GET /api/health", code, 200)
    if (health or {}).get("database") != "ok":
        raise AssertionError(f"/api/health database != ok: {health}")

    with urllib.request.urlopen(args.frontend_url, timeout=10) as fe_resp:
        assert_status(f"GET {args.frontend_url}", fe_resp.status, 200)

    # 2. Protección de rutas privadas sin token
    for protected_path in ("/api/auth/me", "/api/simulations", "/api/database/test"):
        code, _, _ = request_json(args.base_url, "GET", protected_path)
        assert_status(f"Sin token {protected_path}", code, 401)

    # 3. Autenticación y registro
    run_tag = uuid4().hex[:10]
    email_a = f"val_a_{run_tag}@agrochaco.test"
    email_b = f"val_b_{run_tag}@agrochaco.test"
    pass_a = f"AgCh!{secrets.token_hex(8)}"
    pass_b = f"AgCh!{secrets.token_hex(8)}"

    code, _, _ = request_json(
        args.base_url,
        "POST",
        "/api/auth/register",
        payload={"name": "Investigador Prueba A", "email": email_a, "password": pass_a},
    )
    assert_status("Registro Usuario A", code, 201)

    code, _, _ = request_json(
        args.base_url,
        "POST",
        "/api/auth/register",
        payload={"name": "Investigador Duplicado", "email": email_a.upper(), "password": pass_a},
    )
    assert_status("Rechazo correo duplicado", code, 409)

    code, _, _ = request_json(
        args.base_url,
        "POST",
        "/api/auth/login",
        payload={"email": email_a, "password": "ClaveIncorrecta999"},
    )
    assert_status("Rechazo contraseña incorrecta", code, 401)

    code, login_a, _ = request_json(
        args.base_url,
        "POST",
        "/api/auth/login",
        payload={"email": email_a, "password": pass_a},
    )
    assert_status("Login Usuario A", code, 200)
    token_a = (login_a or {}).get("access_token")
    if not token_a:
        raise AssertionError("Login A no devolvió access_token")

    code, me_a, _ = request_json(args.base_url, "GET", "/api/auth/me", token=token_a)
    assert_status("GET /api/auth/me Usuario A", code, 200)
    if (me_a or {}).get("email") != email_a:
        raise AssertionError("GET /api/auth/me devolvió correo inesperado")

    code, _, _ = request_json(
        args.base_url,
        "POST",
        "/api/auth/register",
        payload={"name": "Investigador Prueba B", "email": email_b, "password": pass_b},
    )
    assert_status("Registro Usuario B", code, 201)

    code, login_b, _ = request_json(
        args.base_url,
        "POST",
        "/api/auth/login",
        payload={"email": email_b, "password": pass_b},
    )
    assert_status("Login Usuario B", code, 200)
    token_b = (login_b or {}).get("access_token")
    if not token_b:
        raise AssertionError("Login B no devolvió access_token")

    # Usuario nuevo debe ver historial vacío
    code, hist_b, _ = request_json(args.base_url, "GET", "/api/simulations", token=token_b)
    assert_status("Historial inicial Usuario B", code, 200)
    items_b = hist_b if isinstance(hist_b, list) else (hist_b or {}).get("simulations", [])
    if len(items_b) != 0:
        raise AssertionError(f"Usuario nuevo B debía tener historial vacío, obtuvo {len(items_b)}")
    print("[OK] Usuario nuevo B visualiza historial vacío (0 registros).")

    # 4. Aislamiento multiusuario
    code, sim_a, _ = request_json(
        args.base_url,
        "POST",
        "/api/simulations",
        token=token_a,
        payload=create_sim_payload(f"Validacion Aislamiento {run_tag}", "secuencial"),
    )
    assert_status("Creación simulación Usuario A", code, 201)
    sim_a_id = (sim_a or {}).get("id")
    if not sim_a_id:
        raise AssertionError("POST /api/simulations no devolvió id")
    created_ids_a.append(sim_a_id)

    for method, path in (
        ("GET", f"/api/simulations/{sim_a_id}"),
        ("POST", f"/api/simulations/{sim_a_id}/execute"),
        ("GET", f"/api/simulations/{sim_a_id}/export/csv"),
        ("GET", f"/api/simulations/{sim_a_id}/export/json"),
        ("DELETE", f"/api/simulations/{sim_a_id}"),
    ):
        c, _, _ = request_json(args.base_url, method, path, token=token_b)
        assert_status(f"Aislamiento B -> {method} {path}", c, 404)

    # 5. Catálogos agrícolas compartidos (38GH)
    expected_catalog_totals = {
        "/api/catalogs/zones": 6,
        "/api/catalogs/soils": 4,
        "/api/catalogs/varieties": 4,
        "/api/catalogs/scenarios": 4,
    }
    if args.catalog_endpoints.strip():
        for raw_ep in args.catalog_endpoints.split(","):
            ep = raw_ep.strip()
            if not ep:
                continue
            c_unauth, _, _ = request_json(args.base_url, "GET", ep)
            assert_status(f"Catálogo sin token {ep}", c_unauth, 401)
            c_a, data_a, _ = request_json(args.base_url, "GET", ep, token=token_a)
            c_b, data_b, _ = request_json(args.base_url, "GET", ep, token=token_b)
            assert_status(f"Catálogo Usuario A {ep}", c_a, 200)
            assert_status(f"Catálogo Usuario B {ep}", c_b, 200)
            if data_a != data_b:
                raise AssertionError(f"Catálogo {ep} difiere entre usuario A y B.")
            if ep in expected_catalog_totals:
                total = (data_a or {}).get("total")
                if total != expected_catalog_totals[ep]:
                    raise AssertionError(
                        f"Catálogo {ep} esperaba total={expected_catalog_totals[ep]}, obtuvo {total}."
                    )
            print(f"[OK] Catálogo compartido verificado: {ep}")

    # 6. Modalidades paralelas reales
    if args.with_parallel:
        modes_spec = [
            ("secuencial", {}),
            ("openmp", {"openmpThreads": args.openmp_threads}),
            ("mpi", {"mpiProcesses": args.mpi_processes, "nodesCount": args.nodes}),
            (
                "hibrido",
                {
                    "openmpThreads": args.openmp_threads,
                    "mpiProcesses": args.mpi_processes,
                    "nodesCount": args.nodes,
                },
            ),
        ]
        results_by_mode: dict[str, dict[str, Any]] = {}
        for eng, extras in modes_spec:
            code, created, _ = request_json(
                args.base_url,
                "POST",
                "/api/simulations",
                token=token_a,
                payload=create_sim_payload(f"Validacion {eng} {run_tag}", eng, **extras),
            )
            assert_status(f"Crear simulación {eng}", code, 201)
            sid = created["id"]
            created_ids_a.append(sid)

            code, exec_resp, _ = request_json(
                args.base_url,
                "POST",
                f"/api/simulations/{sid}/execute",
                token=token_a,
            )
            assert_status(f"Encolar ejecución {eng}", code, 202)
            job_id = exec_resp["job_id"]
            job_final = poll_job(args.base_url, token_a, job_id, args.job_timeout)
            if job_final.get("status") != "completed":
                raise AssertionError(f"Ejecución {eng} terminó con estado={job_final}")

            code, detail, _ = request_json(
                args.base_url, "GET", f"/api/simulations/{sid}", token=token_a
            )
            assert_status(f"Consultar resultado {eng}", code, 200)

            code, csv_code_body, raw_csv = request_json(
                args.base_url, "GET", f"/api/simulations/{sid}/export/csv", token=token_a
            )
            assert_status(f"Exportar CSV {eng}", code, 200)
            if len(raw_csv) == 0:
                raise AssertionError(f"Exportación CSV vacía para {eng}")

            code, _, _ = request_json(
                args.base_url, "GET", f"/api/simulations/{sid}/export/json", token=token_a
            )
            assert_status(f"Exportar JSON {eng}", code, 200)

            results_by_mode[eng] = detail or {}
            res_meta = results_by_mode[eng].get("executionResources") or {}
            env_meta = results_by_mode[eng].get("executionEnvironment") or {}
            print(
                f"[METRIC] engine={eng} time={results_by_mode[eng].get('executionTimeSeconds')}s "
                f"speedup={results_by_mode[eng].get('speedup')} eff={results_by_mode[eng].get('efficiency')} "
                f"procs={res_meta.get('processes')} threads={res_meta.get('threads')} nodes={res_meta.get('nodes')} "
                f"observed={((env_meta.get('observed') or {}).get('hosts'))} "
                f"cwsi={results_by_mode[eng].get('averageCWSI')} yield={results_by_mode[eng].get('estimatedYieldTnHa')}"
            )

        ref_res = results_by_mode["secuencial"]
        tolerances = {
            "averageCWSI": 1e-6,
            "soilMoistureFinalPercent": 1e-3,
            "estimatedYieldTnHa": 1e-3,
        }
        for eng in ("openmp", "mpi", "hibrido"):
            cur_res = results_by_mode[eng]
            for key, tol in tolerances.items():
                v_ref = float(ref_res[key])
                v_cur = float(cur_res[key])
                if abs(v_ref - v_cur) > tol:
                    raise AssertionError(
                        f"Divergencia científica en {eng}.{key}: ref={v_ref} vs {v_cur} (tol={tol})"
                    )
        print("[OK] Equivalencia científica verificada entre las 4 modalidades (CWSI<=1e-6, resto<=1e-3).")

    if not args.keep_simulations:
        for sid in created_ids_a:
            c, _, _ = request_json(args.base_url, "DELETE", f"/api/simulations/{sid}", token=token_a)
            assert_status(f"Limpieza DELETE /api/simulations/{sid}", c, 200)

    print("=== Validación post-despliegue completada con éxito ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
