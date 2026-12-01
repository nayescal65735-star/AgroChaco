export type Role = 'investigador' | 'agronomo' | 'operador_hpc' | 'admin';

export interface User {
  id: string;
  name: string;
  email: string;
  role: Role;
  institution: string;
  avatarUrl?: string;
}

export type GranChacoZoneId = 'yacuiba' | 'villamontes' | 'carapari' | 'charagua' | 'machareti' | 'boyuibe';

export interface GranChacoZone {
  id: GranChacoZoneId;
  name: string;
  department: 'Tarija' | 'Santa Cruz' | 'Chuquisaca';
  latitude: number;
  longitude: number;
  annualRainfallMm: number;
  soilDefault: string;
  currentRisk: 'bajo' | 'moderado' | 'severo' | 'critico';
  activeHectares: number;
  averageTempC: number;
  description?: string;
  isActive?: boolean;
}

export type SoilType = 'franco_arenoso' | 'franco_arcilloso' | 'arenoso' | 'franco';

export interface SoilInfo {
  id: SoilType;
  label: string;
  fieldCapacity: number; // Capacidad de campo (%)
  wiltingPoint: number;  // Punto de marchitez permanente (%)
  availableWaterMmPerM: number;
  waterThreshold?: number;
  description?: string;
  isActive?: boolean;
}

export type CornVarietyId = 'chaco_01_criollo' | 'dekalb_7088' | 'iniaf_h1' | 'pioneer_30f35';

export interface CornVariety {
  id: CornVarietyId;
  name: string;
  cycleDays: number;
  potentialYieldTnHa: number;
  droughtResistance: 'Media' | 'Alta' | 'Muy Alta';
  criticalStage: string;
  description?: string;
  isActive?: boolean;
}

export interface DroughtScenarioCatalogItem {
  id: DroughtScenario;
  label: string;
  description: string;
  tempModifierC: number;
  rainMultiplier: number;
  et0Multiplier: number;
  day60ForcedRainMm?: number | null;
  isActive?: boolean;
}

export type SimulationEngine = 'secuencial' | 'openmp' | 'mpi' | 'hibrido';

export type SimulationStatus =
  | 'pending'
  | 'queued'
  | 'running'
  | 'completed'
  | 'failed'
  | 'paused'
  | 'canceled';

export type SimulationJobStatus =
  | 'queued'
  | 'running'
  | 'completed'
  | 'failed'
  | 'canceled';

export interface SimulationJob {
  job_id: string;
  simulation_id: string;
  estado: SimulationJobStatus;
  status: SimulationJobStatus;
  progressPercent: number;
  currentDay: number | null;
  pid: number | null;
  cancelRequested: boolean;
  createdAt: string;
  startedAt: string | null;
  updatedAt: string | null;
  finishedAt: string | null;
  error: string | null;
  error_message: string | null;
}

export interface ExecuteSimulationResponse {
  job_id: string;
  simulation_id: string;
  estado: SimulationJobStatus;
  status: SimulationJobStatus;
  progressPercent: number;
  currentDay: number | null;
  createdAt: string | null;
}

export type DroughtScenario = 'historico' | 'moderado_ssp245' | 'extremo_ssp585' | 'sequia_recente_2023';

export interface GridConfig {
  rows: number;
  cols: number;
  cellSizeMeters: number;
}

export interface SimulationConfig {
  id: string;
  name: string;
  description?: string;
  zone: GranChacoZoneId;
  zoneName: string;
  department: string;
  soilType: SoilType;
  cornVariety: CornVarietyId;
  plantingDate: string;
  simulationDays: number;
  gridConfig: GridConfig;
  initialMoisturePercent: number;
  droughtScenario: DroughtScenario;
  engine: SimulationEngine;
  openmpThreads?: number;
  mpiProcesses?: number;
  nodesCount?: number;
  createdAt: string;
}

export interface WaterBalanceData {
  precipitationMm: number;
  etcMm: number;
  etaMm: number;
  deepDrainageMm: number;
  surfaceRunoffMm: number | null;
  storageInitialMm: number;
  storageFinalMm: number;
  storageChangeMm: number;
  balanceErrorMm: number;
  rootDepthMm: number;
  rootDepthStorageRebaseMm: number;
}

export interface WaterBalanceSummary {
  precipitationTotalMm: number;
  etcTotalMm: number;
  etaTotalMm: number;
  deepDrainageTotalMm: number;
  surfaceRunoffTotalMm: number | null;
  storageInitialMm: number;
  storageFinalMm: number;
  storageChangeMm: number;
  maxDailyBalanceErrorMm: number;
  rootDepthStorageRebaseTotalMm: number;
}

export interface TimelineDataPoint {
  day: number;
  date: string;
  phenologicalStage: string;
  etActual: number;        // mm/día
  etPotential: number;     // mm/día
  cwsi: number;            // Crop Water Stress Index (0 a 1)
  soilMoisture: number;    // %
  precipitation: number;   // mm
  waterBalance?: WaterBalanceData | null;
}

export interface SpatialCell {
  x: number;
  y: number;
  moisture: number;
  cwsi: number;
  riskLevel: 'bajo' | 'moderado' | 'severo' | 'critico';
}

export interface LocalEnvironmentIdentity {
  hostname: string | null;
  machineId: string | null;
  system?: string | null;
  machine?: string | null;
  nodeKind?: string | null;
  source?: string | null;
}

type NodeReference = string[] | number;

export interface ExecutionEnvironment {
  mode: 'local' | 'distributed';
  engine: string;
  requested: { processes: number; threads: number; nodes: number };
  planned?: {
    processes: number;
    threads: number;
    nodes: NodeReference;
    nodeCount?: number;
    slots?: Record<string, number>;
    cpuBudget?: number;
    distribution?: Record<string, { processes: number; threads: number; cpuUsed: number }>;
  };
  effective: {
    processes: number;
    threads: number;
    nodes: NodeReference;
    nodeCount: number;
    nodeCountSource?: string | null;
    slots?: Record<string, number>;
    cpuBudget?: number;
    nodeNamesAvailable?: boolean;
  };
  observed?: {
    placementObserved: boolean;
    consistent: boolean;
    hosts: string[];
    ranks: Array<{ rank: number; size: number; host: string }>;
    source: string | null;
    identitySource?: string | null;
    nodeKind?: string | null;
    localEnvironment?: LocalEnvironmentIdentity | null;
  };
  localEnvironment?: LocalEnvironmentIdentity | null;
  placementObserved: boolean;
  observedHosts: string[];
  observedRanks: Array<{ rank: number; size: number; host: string }>;
  master: string | null;
  hostfile: string | null;
  ssh: Record<string, unknown> | null;
}

export interface SimulationResult {
  id: string;
  config: SimulationConfig;
  status: SimulationStatus;
  progressPercent: number;
  currentDay?: number;
  createdAt: string;
  completedAt?: string;
  executionTimeSeconds?: number;
  speedup?: number | null;
  efficiency?: number | null;
  referenceSimulationId?: string | null;
  referenceExecutionTimeSeconds?: number | null;
  executionEnvironment?: ExecutionEnvironment;
  executionResources?: { processes: number; threads: number; nodes: number };
  averageCWSI?: number;
  soilMoistureFinalPercent?: number;
  yieldLossPercent?: number;
  estimatedYieldTnHa?: number;
  nominalYieldTnHa?: number;
  waterDeficitMm?: number;
  memoryUsageMb?: number;
  waterBalanceSummary?: WaterBalanceSummary | null;
  timelineData: TimelineDataPoint[];
  spatialGrid: SpatialCell[];
  logs: SimulationLog[];
  isDemo?: boolean;
  isHistoricalConfig?: boolean;
  requiresRecalibration?: boolean;
  recalibrationId?: string | null;
  activeJobId?: string | null;
}

export interface SimulationLog {
  timestamp: string;
  level: 'INFO' | 'MPI' | 'OMP' | 'WARN' | 'ERROR';
  message: string;
}

export interface HPCBenchmarkRecord {
  engine: SimulationEngine;
  label: string;
  coresOrProcesses: number;
  nodes: number;
  executionTimeSeconds?: number;
  speedup?: number;
  efficiencyPercent: number;
  computationTimeSec: number;
  communicationTimeSec: number;
  memoryMb: number;
  gflopsEstimate: number;
}

export interface StrongScalingPoint {
  workers: number; // threads or procs
  idealSpeedup: number;
  secuencialSpeedup: number;
  openmpSpeedup: number;
  mpiSpeedup: number;
  hibridoSpeedup: number;
}

export interface SystemHealthStatus {
  backend: 'online' | 'offline' | 'checking';
  database: 'connected' | 'disconnected' | 'checking';
  clusterNodes: number;
  activeJobs: number;
  databaseName?: string;
  backendVersion?: string;
}
