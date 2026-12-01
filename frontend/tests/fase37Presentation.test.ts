import { describe, expect, it } from 'vitest';
import type {
  ExecutionEnvironment,
  SpatialCell,
  TimelineDataPoint,
} from '../src/types';
import {
  buildPhenologicalStages,
  describeExecutionState,
  describeSpatialBlock,
  describeSpatialGrid,
  formatFixed,
  getSparseDayTicks,
  summarizeExecutionEnvironment,
} from '../src/utils/executionPresentation';

const GRID_300 = { rows: 300, cols: 300, cellSizeMeters: 50 };

const SPATIAL_8X8: SpatialCell[] = Array.from({ length: 64 }, (_, index) => ({
  x: index % 8,
  y: Math.floor(index / 8),
  moisture: 18.5,
  cwsi: 0.42,
  riskLevel: 'moderado',
}));

const SPATIAL_2X2: SpatialCell[] = Array.from({ length: 4 }, (_, index) => ({
  x: index % 2,
  y: Math.floor(index / 2),
  moisture: 18.5,
  cwsi: 0.42,
  riskLevel: 'moderado',
}));

function timelinePoint(
  day: number,
  phenologicalStage: string
): TimelineDataPoint {
  return {
    day,
    date: `2026-01-${String(day).padStart(2, '0')}`,
    phenologicalStage,
    etActual: 3.2,
    etPotential: 4.1,
    cwsi: 0.42,
    soilMoisture: 18.5,
    precipitation: 0,
  };
}

const DISTRIBUTED_ENVIRONMENT: ExecutionEnvironment = {
  mode: 'distributed',
  engine: 'hibrido',
  requested: { processes: 3, threads: 2, nodes: 3 },
  planned: {
    processes: 3,
    threads: 2,
    nodes: ['agro-n01', 'agro-n02', 'agro-n03'],
    nodeCount: 3,
  },
  effective: {
    processes: 3,
    threads: 2,
    nodes: ['agro-n01', 'agro-n02', 'agro-n03'],
    nodeCount: 3,
    nodeCountSource: 'observado',
  },
  observed: {
    placementObserved: true,
    consistent: true,
    hosts: ['agro-n01', 'agro-n02', 'agro-n03'],
    ranks: [],
    source: 'mpi-hostname',
    identitySource: 'hostname',
    nodeKind: 'docker-virtual',
  },
  localEnvironment: {
    hostname: 'agro-n01',
    machineId: null,
    system: 'Linux',
    machine: 'x86_64',
    nodeKind: 'docker-virtual',
  },
  placementObserved: true,
  observedHosts: ['agro-n01', 'agro-n02', 'agro-n03'],
  observedRanks: [],
  master: 'agro-n01',
  hostfile: null,
  ssh: null,
};

describe('fase 37: presentación de resultados', () => {
  it('normaliza cero negativo sin alterar valores medidos', () => {
    expect(formatFixed(-0.0004, 3)).toBe('0.000');
    expect(formatFixed(-0, 2)).toBe('0.00');
    expect(formatFixed(0.0012, 3)).toBe('0.001');
    expect(formatFixed(null, 3)).toBe('No disponible');
    expect(formatFixed(Number.NaN, 3)).toBe('No disponible');
  });

  it('describe la malla real y la agregación 8x8 sin llamar celdas a los bloques', () => {
    const presentation = describeSpatialGrid(GRID_300, SPATIAL_8X8);

    expect(presentation).toMatchObject({
      realRows: 300,
      realCols: 300,
      totalCells: 90000,
      visualRows: 8,
      visualCols: 8,
      visualCount: 64,
      isAggregated: true,
    });
    expect(presentation.subtitle).toContain('300 × 300');
    expect(presentation.subtitle).toContain('64 bloques');
    expect(presentation.subtitle).toContain('promedio');
    expect(presentation.subtitle).not.toContain('64 celdas');
  });

  it('indica cuando la visualización no está agregada', () => {
    const presentation = describeSpatialGrid(
      { rows: 2, cols: 2, cellSizeMeters: 50 },
      SPATIAL_2X2
    );

    expect(presentation.isAggregated).toBe(false);
    expect(presentation.subtitle).toContain('visualización completa 2 × 2');
  });

  it('calcula el rango de celdas reales que resume un bloque', () => {
    const presentation = describeSpatialGrid(GRID_300, SPATIAL_8X8);
    const first = describeSpatialBlock(SPATIAL_8X8[0], GRID_300, presentation);
    const last = describeSpatialBlock(SPATIAL_8X8[63], GRID_300, presentation);

    expect(first).toEqual({
      rowStart: 0,
      rowEnd: 37,
      colStart: 0,
      colEnd: 37,
      cellCount: 1369,
    });
    expect(last).toEqual({
      rowStart: 262,
      rowEnd: 300,
      colStart: 262,
      colEnd: 300,
      cellCount: 1444,
    });
  });

  it('reduce etiquetas del eje X conservando extremos y orden', () => {
    const timeline = Array.from({ length: 120 }, (_, index) =>
      timelinePoint(index + 1, 'Emergencia')
    );
    const ticks = getSparseDayTicks(timeline);

    expect(ticks.length).toBeLessThanOrEqual(9);
    expect(ticks[0]).toBe(1);
    expect(ticks[ticks.length - 1]).toBe(120);
    expect(ticks).toEqual([...ticks].sort((a, b) => a - b));
  });

  it('agrupa las etapas fenológicas reales y etiqueta Kc como referencial', () => {
    const timeline = [
      timelinePoint(1, 'Emergencia'),
      timelinePoint(2, 'Emergencia'),
      timelinePoint(3, 'Emergencia'),
      timelinePoint(4, 'Floración'),
      timelinePoint(5, 'Floración'),
    ];
    const stages = buildPhenologicalStages(timeline);

    expect(stages).toHaveLength(2);
    expect(stages[0]).toMatchObject({
      stage: 'Emergencia',
      startDay: 1,
      endDay: 3,
      days: 3,
    });
    expect(stages[0].kcReference).toContain('referencial');
    expect(stages[1]).toMatchObject({
      stage: 'Floración',
      startDay: 4,
      endDay: 5,
      days: 2,
    });
    expect(stages[1].kcReference).toBe('1.20 (referencial)');
  });

  it('prioriza nodos observados y distingue solicitados, planificados y efectivos', () => {
    const summary = summarizeExecutionEnvironment(DISTRIBUTED_ENVIRONMENT);

    expect(summary.modeLabel).toBe('Ejecución distribuida');
    expect(summary.requestedLabel).toContain('3 nodo(s) solicitados');
    expect(summary.requestedLabel).toContain('3 proceso(s) × 2 hilo(s)');
    expect(summary.plannedLabel).toContain('agro-n01, agro-n02, agro-n03');
    expect(summary.effectiveLabel).toContain('3 nodo(s) observados');
    expect(summary.observedLabel).toContain('fuente: mpi-hostname');
    expect(summary.localIdentityLabel).toContain('agro-n01 · Linux · x86_64');
    expect(summary.nodeKindLabel).toBe('docker-virtual');
    expect(summary.placementObserved).toBe(true);
  });

  it('no inventa nodos cuando el entorno no fue reportado', () => {
    const summary = summarizeExecutionEnvironment(null);

    expect(summary.modeLabel).toBe('Entorno de ejecución no reportado');
    expect(summary.observedCount).toBe(0);
    expect(summary.observedLabel).toContain('N/D');
    expect(summary.placementObserved).toBe(false);
  });

  it('deriva los estados reales sin temporizadores ficticios', () => {
    expect(describeExecutionState('queued')).toMatchObject({
      label: 'Encolada',
      tone: 'info',
    });
    expect(describeExecutionState('running').message).toContain('FastAPI');
    expect(describeExecutionState('completed')).toMatchObject({
      label: 'Completada',
      tone: 'success',
    });
    expect(describeExecutionState('canceled')).toMatchObject({
      label: 'Cancelada',
      tone: 'danger',
    });
    expect(
      describeExecutionState('running', { cancelRequested: true })
    ).toMatchObject({
      label: 'Cancelación solicitada',
      tone: 'warning',
    });
    expect(
      describeExecutionState('failed', { error: 'worker sin memoria' }).message
    ).toContain('worker sin memoria');
    expect(describeExecutionState(undefined)).toMatchObject({
      label: 'Estado no reportado',
      tone: 'neutral',
    });
  });
});
