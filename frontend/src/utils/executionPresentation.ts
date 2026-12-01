import type {
  ExecutionEnvironment,
  GridConfig,
  LocalEnvironmentIdentity,
  SimulationJobStatus,
  SimulationStatus,
  SpatialCell,
  TimelineDataPoint,
} from '../types';

export function formatFixed(
  value: number | null | undefined,
  digits: number,
  fallback = 'No disponible'
): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return fallback;
  }
  const threshold = 0.5 * 10 ** -digits;
  const normalized = Math.abs(value) < threshold ? 0 : value;
  return normalized.toFixed(digits);
}

function nodeList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter(
    (item): item is string => typeof item === 'string' && item.trim().length > 0
  );
}

function nodeCount(value: unknown, nodeCountValue?: number): number | null {
  const list = nodeList(value);
  if (list.length > 0) {
    return list.length;
  }
  if (typeof nodeCountValue === 'number' && Number.isFinite(nodeCountValue)) {
    return nodeCountValue;
  }
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value;
  }
  return null;
}

function resourceText(processes: number, threads: number): string {
  return `${processes} proceso(s) × ${threads} hilo(s)`;
}

export interface ExecutionEnvironmentSummary {
  mode: 'local' | 'distributed' | 'unknown';
  modeLabel: string;
  requestedLabel: string;
  plannedLabel: string | null;
  effectiveLabel: string;
  observedLabel: string;
  observedHosts: string[];
  observedCount: number;
  localIdentityLabel: string | null;
  nodeKindLabel: string | null;
  placementObserved: boolean;
}

function localIdentityLabel(
  identity: LocalEnvironmentIdentity | null | undefined
): string | null {
  if (!identity) {
    return null;
  }
  const partes = [identity.hostname, identity.system, identity.machine].filter(
    (parte): parte is string => Boolean(parte)
  );
  return partes.length > 0 ? partes.join(' · ') : 'Identidad local registrada';
}

export function summarizeExecutionEnvironment(
  environment?: ExecutionEnvironment | null
): ExecutionEnvironmentSummary {
  if (!environment) {
    return {
      mode: 'unknown',
      modeLabel: 'Entorno de ejecución no reportado',
      requestedLabel: 'No reportados',
      plannedLabel: null,
      effectiveLabel: 'No reportados',
      observedLabel: 'Sin nodos observados por el motor (N/D)',
      observedHosts: [],
      observedCount: 0,
      localIdentityLabel: null,
      nodeKindLabel: null,
      placementObserved: false,
    };
  }

  const requested = environment.requested;
  const requestedNodes = nodeCount(requested?.nodes);
  const requestedLabel = requested
    ? `${requestedNodes ?? 'N/D'} nodo(s) solicitados · ${resourceText(
        requested.processes,
        requested.threads
      )}`
    : 'No reportados';

  const planned = environment.planned;
  const plannedNodes = planned
    ? nodeCount(planned.nodes, planned.nodeCount)
    : null;
  const plannedHosts = planned ? nodeList(planned.nodes) : [];
  const plannedLabel = planned
    ? `${plannedNodes ?? 'N/D'} nodo(s) planificados${
        plannedHosts.length > 0 ? ` (${plannedHosts.join(', ')})` : ''
      } · ${resourceText(planned.processes, planned.threads)}`
    : null;

  const effective = environment.effective;
  const observedHosts = nodeList(
    environment.observed?.hosts ?? environment.observedHosts
  );
  const effectiveNodes =
    observedHosts.length > 0
      ? `${observedHosts.length} nodo(s) observados`
      : effective?.nodeCountSource === 'sin-evidencia'
        ? 'nodos efectivos sin evidencia'
        : effective?.nodeCount != null
          ? `${effective.nodeCount} nodo(s) reportados por el motor`
          : 'nodos efectivos no reportados';
  const effectiveLabel = effective
    ? `${resourceText(effective.processes, effective.threads)} · ${effectiveNodes}`
    : 'No reportados';

  const source = environment.observed?.source;
  const observedLabel =
    observedHosts.length > 0
      ? `${observedHosts.length} nodo(s): ${observedHosts.join(', ')}${
          source ? ` · fuente: ${source}` : ''
        }`
      : 'Sin nodos observados por el motor (N/D)';

  const identity =
    environment.localEnvironment ?? environment.observed?.localEnvironment;
  const nodeKind =
    environment.observed?.nodeKind ?? identity?.nodeKind ?? null;

  return {
    mode: environment.mode,
    modeLabel:
      environment.mode === 'local'
        ? 'Ejecución local'
        : environment.mode === 'distributed'
          ? 'Ejecución distribuida'
          : 'Entorno de ejecución no reportado',
    requestedLabel,
    plannedLabel,
    effectiveLabel,
    observedLabel,
    observedHosts,
    observedCount: observedHosts.length,
    localIdentityLabel: localIdentityLabel(identity),
    nodeKindLabel: nodeKind,
    placementObserved:
      environment.observed?.placementObserved ?? environment.placementObserved,
  };
}

export interface SpatialGridPresentation {
  realRows: number;
  realCols: number;
  totalCells: number;
  visualRows: number;
  visualCols: number;
  visualCount: number;
  isAggregated: boolean;
  subtitle: string;
}

export function describeSpatialGrid(
  config: GridConfig,
  cells: SpatialCell[]
): SpatialGridPresentation {
  const realRows = Math.max(0, Math.floor(config.rows));
  const realCols = Math.max(0, Math.floor(config.cols));
  const totalCells = realRows * realCols;
  const visualRows = cells.length
    ? Math.max(...cells.map((cell) => cell.y)) + 1
    : 0;
  const visualCols = cells.length
    ? Math.max(...cells.map((cell) => cell.x)) + 1
    : 0;
  const visualCount = cells.length;
  const isAggregated = visualCount > 0 && visualCount < totalCells;

  let subtitle = `Malla real ${realRows} × ${realCols} (${totalCells.toLocaleString(
    'es-BO'
  )} celdas)`;
  if (visualCount === 0) {
    subtitle += ' · sin agregación visual registrada';
  } else if (isAggregated) {
    subtitle += ` · visualización agregada ${visualRows} × ${visualCols} (${visualCount} bloques; cada bloque resume un promedio de celdas reales)`;
  } else {
    subtitle += ` · visualización completa ${visualRows} × ${visualCols}`;
  }

  return {
    realRows,
    realCols,
    totalCells,
    visualRows,
    visualCols,
    visualCount,
    isAggregated,
    subtitle,
  };
}

export interface SpatialBlockDetails {
  rowStart: number;
  rowEnd: number;
  colStart: number;
  colEnd: number;
  cellCount: number;
}

export function describeSpatialBlock(
  cell: SpatialCell,
  _config: GridConfig,
  presentation: SpatialGridPresentation
): SpatialBlockDetails | null {
  if (
    presentation.visualRows <= 0 ||
    presentation.visualCols <= 0 ||
    presentation.realRows <= 0 ||
    presentation.realCols <= 0 ||
    cell.y < 0 ||
    cell.x < 0
  ) {
    return null;
  }
  const rowStart = Math.floor(
    (cell.y * presentation.realRows) / presentation.visualRows
  );
  const rowEnd = Math.min(
    presentation.realRows,
    Math.floor(((cell.y + 1) * presentation.realRows) / presentation.visualRows)
  );
  const colStart = Math.floor(
    (cell.x * presentation.realCols) / presentation.visualCols
  );
  const colEnd = Math.min(
    presentation.realCols,
    Math.floor(((cell.x + 1) * presentation.realCols) / presentation.visualCols)
  );
  if (rowEnd <= rowStart || colEnd <= colStart) {
    return null;
  }
  return {
    rowStart,
    rowEnd,
    colStart,
    colEnd,
    cellCount: (rowEnd - rowStart) * (colEnd - colStart),
  };
}

export function getSparseDayTicks(
  timeline: TimelineDataPoint[],
  maxTicks = 9
): number[] {
  const days = timeline
    .map((point) => point.day)
    .filter((day) => Number.isFinite(day));
  if (days.length <= maxTicks) {
    return Array.from(new Set(days));
  }
  const ticks = new Set<number>([days[0], days[days.length - 1]]);
  const interior = Math.max(0, maxTicks - 2);
  for (let index = 1; index <= interior; index += 1) {
    const position = Math.round((index * (days.length - 1)) / (interior + 1));
    ticks.add(days[position]);
  }
  return Array.from(ticks).sort((a, b) => a - b);
}

export interface PhenologicalStageSpan {
  stage: string;
  startDay: number;
  endDay: number;
  days: number;
  kcReference: string;
}

const KC_REFERENCE: Array<[string, string]> = [
  ['Emergencia', '0.40 (referencial)'],
  ['Desarrollo Vegetativo', 'variable, 0.40–0.80 (referencial)'],
  ['Floración', '1.20 (referencial)'],
  ['Llenado de Grano', '1.05 (referencial)'],
  ['Maduración', 'variable, decreciente (referencial)'],
];

function kcReference(stage: string): string {
  const match = KC_REFERENCE.find(([nombre]) => stage.includes(nombre));
  return match?.[1] ?? 'No reportado por el motor';
}

export function buildPhenologicalStages(
  timeline: TimelineDataPoint[]
): PhenologicalStageSpan[] {
  const ordered = [...timeline].sort((a, b) => a.day - b.day);
  const spans: PhenologicalStageSpan[] = [];

  for (const point of ordered) {
    if (!point.phenologicalStage) {
      continue;
    }
    const last = spans[spans.length - 1];
    if (last && last.stage === point.phenologicalStage) {
      last.endDay = point.day;
      last.days = last.endDay - last.startDay + 1;
    } else {
      spans.push({
        stage: point.phenologicalStage,
        startDay: point.day,
        endDay: point.day,
        days: 1,
        kcReference: kcReference(point.phenologicalStage),
      });
    }
  }

  return spans;
}

export const REFERENCE_PHENOLOGICAL_STAGES: PhenologicalStageSpan[] = [
  {
    stage: 'Emergencia (VE - V2)',
    startDay: 1,
    endDay: 15,
    days: 15,
    kcReference: '0.40 (referencial)',
  },
  {
    stage: 'Desarrollo Vegetativo (V6 - V12)',
    startDay: 16,
    endDay: 45,
    days: 30,
    kcReference: 'variable, 0.40–0.80 (referencial)',
  },
  {
    stage: 'Floración y Polinización (R1)',
    startDay: 46,
    endDay: 68,
    days: 23,
    kcReference: '1.20 (referencial)',
  },
  {
    stage: 'Llenado de Grano (R2 - R4)',
    startDay: 69,
    endDay: 95,
    days: 27,
    kcReference: '1.05 (referencial)',
  },
  {
    stage: 'Maduración Fisiológica (R6)',
    startDay: 96,
    endDay: 120,
    days: 25,
    kcReference: 'variable, decreciente (referencial)',
  },
];

export type ExecutionLifecycleStatus =
  | SimulationStatus
  | SimulationJobStatus
  | 'unknown';

export interface ExecutionStatePresentation {
  status: ExecutionLifecycleStatus;
  label: string;
  message: string;
  tone: 'info' | 'success' | 'warning' | 'danger' | 'neutral';
}

export function describeExecutionState(
  status: ExecutionLifecycleStatus | null | undefined,
  options: { cancelRequested?: boolean; error?: string | null } = {}
): ExecutionStatePresentation {
  const effectiveStatus = status ?? 'unknown';
  if (options.cancelRequested && !['canceled', 'failed', 'completed'].includes(effectiveStatus)) {
    return {
      status: 'canceled',
      label: 'Cancelación solicitada',
      message:
        'La solicitud fue registrada por FastAPI. El worker confirmará el estado final del trabajo.',
      tone: 'warning',
    };
  }

  switch (effectiveStatus) {
    case 'queued':
    case 'pending':
      return {
        status: effectiveStatus,
        label: 'Encolada',
        message:
          'Trabajo encolado en FastAPI. En espera de que el worker inicie la ejecución.',
        tone: 'info',
      };
    case 'running':
      return {
        status: effectiveStatus,
        label: 'En ejecución',
        message:
          'El worker está ejecutando la simulación. El progreso mostrado proviene de FastAPI.',
        tone: 'info',
      };
    case 'completed':
      return {
        status: effectiveStatus,
        label: 'Completada',
        message:
          'Ejecución completada. Los resultados y las métricas HPC reportadas por FastAPI están disponibles.',
        tone: 'success',
      };
    case 'canceled':
      return {
        status: effectiveStatus,
        label: 'Cancelada',
        message: 'La ejecución fue cancelada.',
        tone: 'danger',
      };
    case 'failed':
      return {
        status: effectiveStatus,
        label: 'Fallida',
        message: options.error
          ? `La ejecución falló: ${options.error}`
          : 'La ejecución falló. Consulte el detalle del error reportado por FastAPI.',
        tone: 'danger',
      };
    case 'paused':
      return {
        status: effectiveStatus,
        label: 'Pausada',
        message: 'La ejecución está pausada según el estado reportado por FastAPI.',
        tone: 'warning',
      };
    default:
      return {
        status: 'unknown',
        label: 'Estado no reportado',
        message:
          'FastAPI no reportó un estado de ejecución para esta simulación.',
        tone: 'neutral',
      };
  }
}
