import type {
  GranChacoZone,
  SoilInfo,
  SoilType,
  CornVariety,
  CornVarietyId,
  DroughtScenario,
} from '../types';

export const GRAN_CHACO_ZONES: GranChacoZone[] = [
  {
    id: 'yacuiba',
    name: 'Yacuiba',
    department: 'Tarija',
    latitude: -22.0167,
    longitude: -63.6833,
    annualRainfallMm: 780,
    soilDefault: 'Franco-arenoso',
    currentRisk: 'severo',
    activeHectares: 24500,
    averageTempC: 31.4,
  },
  {
    id: 'villamontes',
    name: 'Villa Montes',
    department: 'Tarija',
    latitude: -21.2592,
    longitude: -63.4694,
    annualRainfallMm: 620,
    soilDefault: 'Arenoso',
    currentRisk: 'critico',
    activeHectares: 18200,
    averageTempC: 34.8,
  },
  {
    id: 'charagua',
    name: 'Charagua Iyambae',
    department: 'Santa Cruz',
    latitude: -19.7892,
    longitude: -63.2083,
    annualRainfallMm: 590,
    soilDefault: 'Franco-arcilloso',
    currentRisk: 'severo',
    activeHectares: 32000,
    averageTempC: 33.1,
  },
  {
    id: 'machareti',
    name: 'Macharetí',
    department: 'Chuquisaca',
    latitude: -20.8033,
    longitude: -63.3644,
    annualRainfallMm: 540,
    soilDefault: 'Franco-arenoso',
    currentRisk: 'critico',
    activeHectares: 14800,
    averageTempC: 33.9,
  },
  {
    id: 'carapari',
    name: 'Caraparí',
    department: 'Tarija',
    latitude: -21.8267,
    longitude: -63.7433,
    annualRainfallMm: 890,
    soilDefault: 'Franco',
    currentRisk: 'moderado',
    activeHectares: 11500,
    averageTempC: 28.5,
  },
  {
    id: 'boyuibe',
    name: 'Boyuibe',
    department: 'Santa Cruz',
    latitude: -20.4317,
    longitude: -63.2831,
    annualRainfallMm: 610,
    soilDefault: 'Arenoso',
    currentRisk: 'moderado',
    activeHectares: 9400,
    averageTempC: 32.2,
  },
];

export const SOIL_INFOS: SoilInfo[] = [
  {
    id: 'franco_arenoso',
    label: 'Franco-Arenoso (Típico Chaco Central)',
    fieldCapacity: 18.5,
    wiltingPoint: 8.2,
    availableWaterMmPerM: 103,
  },
  {
    id: 'franco_arcilloso',
    label: 'Franco-Arcilloso (Aluvial Pilcomayo)',
    fieldCapacity: 31.0,
    wiltingPoint: 17.5,
    availableWaterMmPerM: 135,
  },
  {
    id: 'arenoso',
    label: 'Arenoso (Dunas paleo eólicas de Charagua)',
    fieldCapacity: 12.0,
    wiltingPoint: 4.8,
    availableWaterMmPerM: 72,
  },
  {
    id: 'franco',
    label: 'Franco Equilibrado (Pie de Monte)',
    fieldCapacity: 24.0,
    wiltingPoint: 11.0,
    availableWaterMmPerM: 130,
  },
];

export interface MoistureLimits {
  min: number;
  max: number;
  default: number;
}

export function limitesHumedadInicial(soilType: SoilType): MoistureLimits {
  const suelo = SOIL_INFOS.find((item) => item.id === soilType);
  if (!suelo) {
    throw new Error(`Tipo de suelo desconocido: ${soilType}`);
  }
  const min = suelo.wiltingPoint;
  const max = suelo.fieldCapacity;
  return {
    min,
    max,
    default: Number(((min + max) / 2).toFixed(2)),
  };
}

export function humedadDentroDeLimites(soilType: SoilType, valor: number): boolean {
  if (!Number.isFinite(valor)) return false;
  const { min, max } = limitesHumedadInicial(soilType);
  return valor >= min && valor <= max;
}

export function ajustarHumedadInicial(soilType: SoilType, valor: number): number {
  if (!Number.isFinite(valor)) return limitesHumedadInicial(soilType).default;
  const { min, max } = limitesHumedadInicial(soilType);
  return Math.min(max, Math.max(min, Number(valor.toFixed(2))));
}

export const CORN_VARIETIES: CornVariety[] = [
  {
    id: 'chaco_01_criollo',
    name: 'Chaco 01 Criollo Blanco',
    cycleDays: 125,
    potentialYieldTnHa: 3.8,
    droughtResistance: 'Muy Alta',
    criticalStage: 'Floración (R1) - Alta rusticidad radicular',
  },
  {
    id: 'iniaf_h1',
    name: 'INIAF H1 Chaqueño',
    cycleDays: 120,
    potentialYieldTnHa: 5.4,
    droughtResistance: 'Alta',
    criticalStage: 'Espigamiento a llenado de grano (R1-R3)',
  },
  {
    id: 'dekalb_7088',
    name: 'Dekalb DKB 7088',
    cycleDays: 115,
    potentialYieldTnHa: 6.8,
    droughtResistance: 'Media',
    criticalStage: 'Panoja y fecundación',
  },
  {
    id: 'pioneer_30f35',
    name: 'Pioneer 30F35 VyR',
    cycleDays: 118,
    potentialYieldTnHa: 6.1,
    droughtResistance: 'Alta',
    criticalStage: 'Floración femenina (R1)',
  },
];

export interface DroughtScenarioInfo {
  id: DroughtScenario;
  label: string;
  description: string;
  tempModifierC: number;
  rainMultiplier: number;
  et0Multiplier: number;
}

export const DROUGHT_SCENARIOS: DroughtScenarioInfo[] = [
  {
    id: 'historico',
    label: 'Histórico base referencial (modelo sintético determinista)',
    description: 'Sin perturbación climática adicional (+0.0 °C, precipitación ×1.00, ET0 ×1.00).',
    tempModifierC: 0.0,
    rainMultiplier: 1.0,
    et0Multiplier: 1.0,
  },
  {
    id: 'moderado_ssp245',
    label: 'Sequía moderada tipo SSP2-4.5 (+1.5 °C, lluvia ×0.75)',
    description: 'Perturbación sintética determinista (+1.5 °C, precipitación ×0.75, ET0 ×1.10).',
    tempModifierC: 1.5,
    rainMultiplier: 0.75,
    et0Multiplier: 1.1,
  },
  {
    id: 'extremo_ssp585',
    label: 'Sequía severa tipo SSP5-8.5 (+3.2 °C, lluvia ×0.45)',
    description: 'Perturbación sintética determinista (+3.2 °C, precipitación ×0.45, ET0 ×1.25).',
    tempModifierC: 3.2,
    rainMultiplier: 0.45,
    et0Multiplier: 1.25,
  },
  {
    id: 'sequia_recente_2023',
    label: 'Sequía extrema tipo evento 2023 (+2.8 °C, lluvia ×0.50)',
    description: 'Perturbación sintética determinista (+2.8 °C, precipitación ×0.50, ET0 ×1.20 y 2.0 mm en día 60).',
    tempModifierC: 2.8,
    rainMultiplier: 0.5,
    et0Multiplier: 1.2,
  },
];

export function soilLabel(soilType: SoilType | string): string {
  return SOIL_INFOS.find((item) => item.id === soilType)?.label ?? soilType;
}

export function varietyLabel(varietyId: CornVarietyId | string): string {
  return CORN_VARIETIES.find((item) => item.id === varietyId)?.name ?? varietyId;
}

export function scenarioLabel(scenarioId: DroughtScenario | string): string {
  return DROUGHT_SCENARIOS.find((item) => item.id === scenarioId)?.label ?? scenarioId;
}

export const SCIENTIFIC_CONSTANTS = {
  fao56Description: 'Ecuación de Penman-Monteith (FAO-56) para evapotranspiración de referencia (ET0) diaria calculada con radiación neta, velocidad de viento a 2m, temperatura media y presión de vapor.',
  cwsiFormula: 'CWSI = 1 - (ET_actual / ET_potencial) = (dT - dT_lleno) / (dT_seco - dT_lleno)',
  cornKcStages: [
    { stage: 'Inicial (VE - V2)', durationDays: 20, kc: 0.40 },
    { stage: 'Desarrollo (V3 - V12)', durationDays: 35, kc: 0.80 },
    { stage: 'Media estación / Floración (R1 - R2)', durationDays: 40, kc: 1.20 },
    { stage: 'Fin de estación / Maduración (R3 - R6)', durationDays: 25, kc: 0.60 },
  ],
};
