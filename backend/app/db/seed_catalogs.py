"""Carga inicial idempotente de los 18 registros de catálogos agrícolas soportados por el motor C++."""

from decimal import Decimal
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models.catalogos import (
    EscenarioSequia,
    TipoSuelo,
    VariedadMaiz,
    ZonaGeografica,
)


ZONAS_INICIALES = [
    {
        "id": "yacuiba",
        "nombre": "Yacuiba",
        "departamento": "Tarija",
        "latitud": Decimal("-22.016700"),
        "longitud": Decimal("-63.683300"),
        "lluvia_anual_mm": Decimal("780.00"),
        "temperatura_media_c": Decimal("31.40"),
        "suelo_defecto": "Franco-arenoso",
        "riesgo_referencia": "severo",
        "superficie_referencia_ha": 24500,
        "descripcion": "Municipio chaqueño de Tarija; parámetros climáticos referenciales locales del motor.",
        "activo": True,
    },
    {
        "id": "villamontes",
        "nombre": "Villa Montes",
        "departamento": "Tarija",
        "latitud": Decimal("-21.259200"),
        "longitud": Decimal("-63.469400"),
        "lluvia_anual_mm": Decimal("620.00"),
        "temperatura_media_c": Decimal("34.80"),
        "suelo_defecto": "Arenoso",
        "riesgo_referencia": "critico",
        "superficie_referencia_ha": 18200,
        "descripcion": "Municipio chaqueño de Tarija; parámetros climáticos referenciales locales del motor.",
        "activo": True,
    },
    {
        "id": "carapari",
        "nombre": "Caraparí",
        "departamento": "Tarija",
        "latitud": Decimal("-21.826700"),
        "longitud": Decimal("-63.743300"),
        "lluvia_anual_mm": Decimal("890.00"),
        "temperatura_media_c": Decimal("28.50"),
        "suelo_defecto": "Franco",
        "riesgo_referencia": "moderado",
        "superficie_referencia_ha": 11500,
        "descripcion": "Municipio chaqueño de Tarija; parámetros climáticos referenciales locales del motor.",
        "activo": True,
    },
    {
        "id": "charagua",
        "nombre": "Charagua Iyambae",
        "departamento": "Santa Cruz",
        "latitud": Decimal("-19.789200"),
        "longitud": Decimal("-63.208300"),
        "lluvia_anual_mm": Decimal("590.00"),
        "temperatura_media_c": Decimal("33.10"),
        "suelo_defecto": "Franco-arcilloso",
        "riesgo_referencia": "severo",
        "superficie_referencia_ha": 32000,
        "descripcion": "Municipio chaqueño de Santa Cruz; parámetros climáticos referenciales locales del motor.",
        "activo": True,
    },
    {
        "id": "machareti",
        "nombre": "Macharetí",
        "departamento": "Chuquisaca",
        "latitud": Decimal("-20.803300"),
        "longitud": Decimal("-63.364400"),
        "lluvia_anual_mm": Decimal("540.00"),
        "temperatura_media_c": Decimal("33.90"),
        "suelo_defecto": "Franco-arenoso",
        "riesgo_referencia": "critico",
        "superficie_referencia_ha": 14800,
        "descripcion": "Municipio chaqueño de Chuquisaca; parámetros climáticos referenciales locales del motor.",
        "activo": True,
    },
    {
        "id": "boyuibe",
        "nombre": "Boyuibe",
        "departamento": "Santa Cruz",
        "latitud": Decimal("-20.431700"),
        "longitud": Decimal("-63.283100"),
        "lluvia_anual_mm": Decimal("610.00"),
        "temperatura_media_c": Decimal("32.20"),
        "suelo_defecto": "Arenoso",
        "riesgo_referencia": "moderado",
        "superficie_referencia_ha": 9400,
        "descripcion": "Municipio chaqueño de Santa Cruz; parámetros climáticos referenciales locales del motor.",
        "activo": True,
    },
]

SUELOS_INICIALES = [
    {
        "id": "franco_arenoso",
        "nombre": "Franco-Arenoso (Típico Chaco Central)",
        "descripcion": "Suelo referencial franco-arenoso; rango físico de humedad inicial 8.20% a 18.50%.",
        "capacidad_campo": Decimal("18.50"),
        "punto_marchitez": Decimal("8.20"),
        "agua_disponible_mm_m": Decimal("103.00"),
        "umbral_hidrico": Decimal("51.50"),
        "activo": True,
    },
    {
        "id": "franco_arcilloso",
        "nombre": "Franco-Arcilloso (Aluvial Pilcomayo)",
        "descripcion": "Suelo referencial franco-arcilloso; rango físico de humedad inicial 17.50% a 31.00%.",
        "capacidad_campo": Decimal("31.00"),
        "punto_marchitez": Decimal("17.50"),
        "agua_disponible_mm_m": Decimal("135.00"),
        "umbral_hidrico": Decimal("67.50"),
        "activo": True,
    },
    {
        "id": "arenoso",
        "nombre": "Arenoso (Dunas paleo eólicas de Charagua)",
        "descripcion": "Suelo referencial arenoso; rango físico de humedad inicial 4.80% a 12.00%.",
        "capacidad_campo": Decimal("12.00"),
        "punto_marchitez": Decimal("4.80"),
        "agua_disponible_mm_m": Decimal("72.00"),
        "umbral_hidrico": Decimal("36.00"),
        "activo": True,
    },
    {
        "id": "franco",
        "nombre": "Franco Equilibrado (Pie de Monte)",
        "descripcion": "Suelo referencial franco equilibrado; rango físico de humedad inicial 11.00% a 24.00%.",
        "capacidad_campo": Decimal("24.00"),
        "punto_marchitez": Decimal("11.00"),
        "agua_disponible_mm_m": Decimal("130.00"),
        "umbral_hidrico": Decimal("65.00"),
        "activo": True,
    },
]

VARIEDADES_INICIALES = [
    {
        "id": "chaco_01_criollo",
        "nombre": "Chaco 01 Criollo Blanco",
        "descripcion": "Variedad referencial de ciclo 125 días y rendimiento potencial 3.8 tn/ha.",
        "dias_ciclo": 125,
        "rendimiento_potencial_tn_ha": Decimal("3.80"),
        "resistencia_sequia": "Muy Alta",
        "etapa_critica": "Floración (R1) - Alta rusticidad radicular",
        "activo": True,
    },
    {
        "id": "iniaf_h1",
        "nombre": "INIAF H1 Chaqueño",
        "descripcion": "Variedad referencial de ciclo 120 días y rendimiento potencial 5.4 tn/ha.",
        "dias_ciclo": 120,
        "rendimiento_potencial_tn_ha": Decimal("5.40"),
        "resistencia_sequia": "Alta",
        "etapa_critica": "Espigamiento a llenado de grano (R1-R3)",
        "activo": True,
    },
    {
        "id": "dekalb_7088",
        "nombre": "Dekalb DKB 7088",
        "descripcion": "Variedad referencial de ciclo 115 días y rendimiento potencial 6.8 tn/ha.",
        "dias_ciclo": 115,
        "rendimiento_potencial_tn_ha": Decimal("6.80"),
        "resistencia_sequia": "Media",
        "etapa_critica": "Panoja y fecundación",
        "activo": True,
    },
    {
        "id": "pioneer_30f35",
        "nombre": "Pioneer 30F35 VyR",
        "descripcion": "Variedad referencial de ciclo 118 días y rendimiento potencial 6.1 tn/ha.",
        "dias_ciclo": 118,
        "rendimiento_potencial_tn_ha": Decimal("6.10"),
        "resistencia_sequia": "Alta",
        "etapa_critica": "Floración femenina (R1)",
        "activo": True,
    },
]

ESCENARIOS_INICIALES = [
    {
        "id": "historico",
        "nombre": "Histórico base referencial (modelo sintético determinista)",
        "descripcion": "Sin perturbación climática adicional (+0.0 °C, precipitación ×1.00, ET0 ×1.00).",
        "modificador_temperatura_c": Decimal("0.00"),
        "multiplicador_precipitacion": Decimal("1.00"),
        "multiplicador_et0": Decimal("1.00"),
        "lluvia_forzada_dia60_mm": None,
        "activo": True,
    },
    {
        "id": "moderado_ssp245",
        "nombre": "Sequía moderada tipo SSP2-4.5 (+1.5 °C, lluvia ×0.75)",
        "descripcion": "Perturbación sintética determinista (+1.5 °C, precipitación ×0.75, ET0 ×1.10).",
        "modificador_temperatura_c": Decimal("1.50"),
        "multiplicador_precipitacion": Decimal("0.75"),
        "multiplicador_et0": Decimal("1.10"),
        "lluvia_forzada_dia60_mm": None,
        "activo": True,
    },
    {
        "id": "extremo_ssp585",
        "nombre": "Sequía severa tipo SSP5-8.5 (+3.2 °C, lluvia ×0.45)",
        "descripcion": "Perturbación sintética determinista (+3.2 °C, precipitación ×0.45, ET0 ×1.25).",
        "modificador_temperatura_c": Decimal("3.20"),
        "multiplicador_precipitacion": Decimal("0.45"),
        "multiplicador_et0": Decimal("1.25"),
        "lluvia_forzada_dia60_mm": None,
        "activo": True,
    },
    {
        "id": "sequia_recente_2023",
        "nombre": "Sequía extrema tipo evento 2023 (+2.8 °C, lluvia ×0.50)",
        "descripcion": "Perturbación sintética determinista (+2.8 °C, precipitación ×0.50, ET0 ×1.20 y 2.0 mm en día 60).",
        "modificador_temperatura_c": Decimal("2.80"),
        "multiplicador_precipitacion": Decimal("0.50"),
        "multiplicador_et0": Decimal("1.20"),
        "lluvia_forzada_dia60_mm": Decimal("2.00"),
        "activo": True,
    },
]


def _seed_model(db: Session, model_cls, rows: list[dict]) -> int:
    inserted = 0
    for row in rows:
        if db.get(model_cls, row["id"]) is None:
            db.add(model_cls(**row))
            inserted += 1
    return inserted


def seed_catalogs(db: Session | None = None) -> dict[str, int]:
    """Inserta los 18 registros de catálogos agrícolas de forma idempotente."""
    cierre_propio = False
    if db is None:
        db = SessionLocal()
        cierre_propio = True

    try:
        counts = {
            "zonas": _seed_model(db, ZonaGeografica, ZONAS_INICIALES),
            "suelos": _seed_model(db, TipoSuelo, SUELOS_INICIALES),
            "variedades": _seed_model(db, VariedadMaiz, VARIEDADES_INICIALES),
            "escenarios": _seed_model(db, EscenarioSequia, ESCENARIOS_INICIALES),
        }
        db.commit()
        return counts
    except Exception:
        db.rollback()
        raise
    finally:
        if cierre_propio:
            db.close()


if __name__ == "__main__":
    resultado = seed_catalogs()
    total_nuevos = sum(resultado.values())
    print(f"[OK] Carga inicial de catálogos completada. Registros nuevos: {total_nuevos} ({resultado}).")
