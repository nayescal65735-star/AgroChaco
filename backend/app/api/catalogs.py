"""Endpoints autenticados de consulta de catálogos agrícolas y validación contra PostgreSQL."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.db.database import get_db
from app.models.catalogos import (
    EscenarioSequia,
    TipoSuelo,
    VariedadMaiz,
    ZonaGeografica,
)


MOTOR_ZONE_IDS = frozenset(
    {"yacuiba", "villamontes", "carapari", "charagua", "machareti", "boyuibe"}
)
MOTOR_SOIL_IDS = frozenset(
    {"franco_arenoso", "franco_arcilloso", "arenoso", "franco"}
)
MOTOR_VARIETY_IDS = frozenset(
    {"chaco_01_criollo", "iniaf_h1", "dekalb_7088", "pioneer_30f35"}
)
MOTOR_SCENARIO_IDS = frozenset(
    {"historico", "moderado_ssp245", "extremo_ssp585", "sequia_recente_2023"}
)

router = APIRouter(
    prefix="/api/catalogs",
    tags=["Catalogs"],
    dependencies=[Depends(get_current_user)],
)


def _serialize_zone(zona: ZonaGeografica) -> dict[str, Any]:
    return {
        "id": zona.id,
        "name": zona.nombre,
        "department": zona.departamento,
        "latitude": float(zona.latitud),
        "longitude": float(zona.longitud),
        "annualRainfallMm": float(zona.lluvia_anual_mm),
        "averageTempC": float(zona.temperatura_media_c),
        "soilDefault": zona.suelo_defecto,
        "currentRisk": zona.riesgo_referencia,
        "activeHectares": int(zona.superficie_referencia_ha),
        "description": zona.descripcion,
        "isActive": bool(zona.activo),
    }


def _serialize_soil(suelo: TipoSuelo) -> dict[str, Any]:
    return {
        "id": suelo.id,
        "label": suelo.nombre,
        "description": suelo.descripcion,
        "fieldCapacity": float(suelo.capacidad_campo),
        "wiltingPoint": float(suelo.punto_marchitez),
        "availableWaterMmPerM": float(suelo.agua_disponible_mm_m),
        "waterThreshold": float(suelo.umbral_hidrico),
        "isActive": bool(suelo.activo),
    }


def _serialize_variety(variedad: VariedadMaiz) -> dict[str, Any]:
    return {
        "id": variedad.id,
        "name": variedad.nombre,
        "description": variedad.descripcion,
        "cycleDays": int(variedad.dias_ciclo),
        "potentialYieldTnHa": float(variedad.rendimiento_potencial_tn_ha),
        "droughtResistance": variedad.resistencia_sequia,
        "criticalStage": variedad.etapa_critica,
        "isActive": bool(variedad.activo),
    }


def _serialize_scenario(escenario: EscenarioSequia) -> dict[str, Any]:
    return {
        "id": escenario.id,
        "label": escenario.nombre,
        "description": escenario.descripcion,
        "tempModifierC": float(escenario.modificador_temperatura_c),
        "rainMultiplier": float(escenario.multiplicador_precipitacion),
        "et0Multiplier": float(escenario.multiplicador_et0),
        "day60ForcedRainMm": (
            float(escenario.lluvia_forzada_dia60_mm)
            if escenario.lluvia_forzada_dia60_mm is not None
            else None
        ),
        "isActive": bool(escenario.activo),
    }


@router.get("/zones")
def list_zones(
    department: str | None = Query(default=None, min_length=2, max_length=50),
    db: Session = Depends(get_db),
):
    todas = list(
        db.execute(
            select(ZonaGeografica)
            .where(ZonaGeografica.activo.is_(True))
            .order_by(ZonaGeografica.departamento, ZonaGeografica.nombre)
        )
        .scalars()
        .all()
    )
    departments = sorted({z.departamento for z in todas})
    if department and department.strip():
        dept_norm = department.strip().lower()
        filtradas = [z for z in todas if z.departamento.lower() == dept_norm]
    else:
        filtradas = todas

    return {
        "total": len(filtradas),
        "departments": departments,
        "zones": [_serialize_zone(z) for z in filtradas],
    }


@router.get("/soils")
def list_soils(db: Session = Depends(get_db)):
    suelos = list(
        db.execute(
            select(TipoSuelo)
            .where(TipoSuelo.activo.is_(True))
            .order_by(TipoSuelo.nombre)
        )
        .scalars()
        .all()
    )
    return {
        "total": len(suelos),
        "soils": [_serialize_soil(s) for s in suelos],
    }


@router.get("/varieties")
def list_varieties(db: Session = Depends(get_db)):
    variedades = list(
        db.execute(
            select(VariedadMaiz)
            .where(VariedadMaiz.activo.is_(True))
            .order_by(VariedadMaiz.nombre)
        )
        .scalars()
        .all()
    )
    return {
        "total": len(variedades),
        "varieties": [_serialize_variety(v) for v in variedades],
    }


@router.get("/scenarios")
def list_scenarios(db: Session = Depends(get_db)):
    escenarios = list(
        db.execute(
            select(EscenarioSequia)
            .where(EscenarioSequia.activo.is_(True))
            .order_by(EscenarioSequia.modificador_temperatura_c)
        )
        .scalars()
        .all()
    )
    return {
        "total": len(escenarios),
        "scenarios": [_serialize_scenario(e) for e in escenarios],
    }


def validar_catalogos_simulacion(
    db: Session,
    *,
    zone_id: str,
    department: str,
    soil_id: str,
    variety_id: str,
    scenario_id: str,
    initial_moisture: Decimal,
) -> tuple[ZonaGeografica, TipoSuelo, VariedadMaiz, EscenarioSequia]:
    """Verifica existencia, estado activo y compatibilidad con el motor C++ de los 4 catálogos."""
    if zone_id not in MOTOR_ZONE_IDS:
        raise HTTPException(
            status_code=422,
            detail=f"Zona geográfica '{zone_id}' no compatible con el motor científico.",
        )
    if soil_id not in MOTOR_SOIL_IDS:
        raise HTTPException(
            status_code=422,
            detail=f"Tipo de suelo '{soil_id}' no compatible con el motor científico.",
        )
    if variety_id not in MOTOR_VARIETY_IDS:
        raise HTTPException(
            status_code=422,
            detail=f"Variedad de maíz '{variety_id}' no compatible con el motor científico.",
        )
    if scenario_id not in MOTOR_SCENARIO_IDS:
        raise HTTPException(
            status_code=422,
            detail=f"Escenario de sequía '{scenario_id}' no compatible con el motor científico.",
        )

    zona = db.get(ZonaGeografica, zone_id)
    if zona is None or not zona.activo:
        raise HTTPException(
            status_code=422,
            detail=f"La zona geográfica '{zone_id}' no existe o está inactiva en PostgreSQL.",
        )
    if zona.departamento != department:
        raise HTTPException(
            status_code=422,
            detail=(
                f"La zona '{zona.nombre}' pertenece al departamento '{zona.departamento}', "
                f"no a '{department}'."
            ),
        )

    suelo = db.get(TipoSuelo, soil_id)
    if suelo is None or not suelo.activo:
        raise HTTPException(
            status_code=422,
            detail=f"El tipo de suelo '{soil_id}' no existe o está inactivo en PostgreSQL.",
        )
    if initial_moisture < suelo.punto_marchitez or initial_moisture > suelo.capacidad_campo:
        raise HTTPException(
            status_code=422,
            detail=(
                f"La humedad inicial ({initial_moisture}%) debe estar entre "
                f"{suelo.punto_marchitez}% y {suelo.capacidad_campo}% para '{suelo.nombre}'."
            ),
        )

    variedad = db.get(VariedadMaiz, variety_id)
    if variedad is None or not variedad.activo:
        raise HTTPException(
            status_code=422,
            detail=f"La variedad de maíz '{variety_id}' no existe o está inactiva en PostgreSQL.",
        )

    escenario = db.get(EscenarioSequia, scenario_id)
    if escenario is None or not escenario.activo:
        raise HTTPException(
            status_code=422,
            detail=f"El escenario de sequía '{scenario_id}' no existe o está inactivo en PostgreSQL.",
        )

    return zona, suelo, variedad, escenario


def validar_suelo_activo(db: Session, soil_id: str) -> TipoSuelo:
    if soil_id not in MOTOR_SOIL_IDS:
        raise HTTPException(
            status_code=422,
            detail=f"Tipo de suelo '{soil_id}' no compatible con el motor científico.",
        )
    suelo = db.get(TipoSuelo, soil_id)
    if suelo is None or not suelo.activo:
        raise HTTPException(
            status_code=422,
            detail=f"El tipo de suelo '{soil_id}' no existe o está inactivo en PostgreSQL.",
        )
    return suelo
