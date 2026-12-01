import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import {
  CORN_VARIETIES,
  DROUGHT_SCENARIOS,
  GRAN_CHACO_ZONES,
  SOIL_INFOS,
  scenarioLabel,
  soilLabel,
  varietyLabel,
} from '../src/services/mockData';

const mocks = vi.hoisted(() => ({
  createSimulation: vi.fn(),
  navigate: vi.fn(),
  setActiveSimulationId: vi.fn(),
  deleteSimulation: vi.fn(),
}));

vi.mock('../src/context', () => ({
  useSimulations: () => ({
    createSimulation: mocks.createSimulation,
    simulations: [
      {
        id: 'SIM-TEST-38',
        config: {
          id: 'SIM-TEST-38',
          name: 'Prueba Catálogos',
          zone: 'charagua',
          zoneName: 'Charagua Iyambae',
          department: 'Santa Cruz',
          soilType: 'franco_arenoso',
          cornVariety: 'chaco_01_criollo',
          plantingDate: '2026-11-15',
          simulationDays: 120,
          gridConfig: { rows: 50, cols: 50, cellSizeMeters: 50 },
          initialMoisturePercent: 14,
          droughtScenario: 'extremo_ssp585',
          engine: 'secuencial',
          createdAt: '2026-11-20T12:00:00Z',
        },
        status: 'completed',
        progressPercent: 100,
        createdAt: '2026-11-20T12:00:00Z',
        timelineData: [],
        spatialGrid: [],
        logs: [],
      },
    ],
    setActiveSimulationId: mocks.setActiveSimulationId,
    deleteSimulation: mocks.deleteSimulation,
  }),
}));

vi.mock('../src/services/api', () => ({
  mensajeErrorApi: (error: unknown, fallback: string) =>
    error instanceof Error && error.message ? error.message : fallback,
  catalogService: {
    getZones: vi.fn(async (dept?: string) => ({
      total: GRAN_CHACO_ZONES.length,
      departments: ['Chuquisaca', 'Santa Cruz', 'Tarija'],
      zones: dept
        ? GRAN_CHACO_ZONES.filter((z) => z.department === dept)
        : GRAN_CHACO_ZONES,
    })),
    getSoils: vi.fn(async () => ({ total: SOIL_INFOS.length, soils: SOIL_INFOS })),
    getVarieties: vi.fn(async () => ({
      total: CORN_VARIETIES.length,
      varieties: CORN_VARIETIES,
    })),
    getScenarios: vi.fn(async () => ({
      total: DROUGHT_SCENARIOS.length,
      scenarios: DROUGHT_SCENARIOS,
    })),
  },
}));

vi.mock('react-router-dom', async () => {
  const real = await vi.importActual<typeof import('react-router-dom')>(
    'react-router-dom'
  );
  return { ...real, useNavigate: () => mocks.navigate };
});

import { NewSimulation } from '../src/pages/NewSimulation';
import { History } from '../src/pages/History';

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('Fase 38: Coherencia de presentación en los cuatro catálogos', () => {
  it('mantiene las cantidades exactas y etiquetas legibles de los cuatro catálogos', () => {
    expect(GRAN_CHACO_ZONES).toHaveLength(6);
    expect(SOIL_INFOS).toHaveLength(4);
    expect(CORN_VARIETIES).toHaveLength(4);
    expect(DROUGHT_SCENARIOS).toHaveLength(4);

    for (const soil of SOIL_INFOS) {
      expect(soil.fieldCapacity).toBeGreaterThan(soil.wiltingPoint);
      expect(soil.availableWaterMmPerM).toBeCloseTo(
        (soil.fieldCapacity - soil.wiltingPoint) * 10,
        6
      );
      expect(soilLabel(soil.id)).toBe(soil.label);
    }

    for (const variety of CORN_VARIETIES) {
      expect(varietyLabel(variety.id)).toBe(variety.name);
    }

    for (const scenario of DROUGHT_SCENARIOS) {
      expect(scenarioLabel(scenario.id)).toBe(scenario.label);
    }
  });

  it('alinea las etiquetas de escenarios en NewSimulation con los parámetros reales del motor', async () => {
    render(
      <MemoryRouter>
        <NewSimulation />
      </MemoryRouter>
    );

    const scenarioSelect = await screen.findByLabelText('Escenario de Sequía y Proyección');
    const optionsText = Array.from(scenarioSelect.querySelectorAll('option')).map(
      (opt) => opt.textContent ?? ''
    );

    expect(optionsText).toHaveLength(4);
    expect(optionsText.some((text) => text.includes('+3.2 °C'))).toBe(true);
    expect(optionsText.some((text) => text.includes('+3.0°C'))).toBe(false);
    expect(optionsText.some((text) => text.includes('CMIP6'))).toBe(false);
    expect(optionsText.some((text) => text.includes('Promedios SENAMHI 1991-2020'))).toBe(
      false
    );
    expect(screen.getByText(/generador determinista sintético/i)).toBeTruthy();
  });

  it('usa nombres consistentes de zonas y etiquetas legibles en History', () => {
    render(
      <MemoryRouter>
        <History />
      </MemoryRouter>
    );

    const zoneSelect = screen.getByLabelText('Zona Chaqueña');
    const zoneOptions = Array.from(zoneSelect.querySelectorAll('option')).map(
      (opt) => opt.textContent ?? ''
    );

    expect(zoneOptions).toContain('Charagua Iyambae (Santa Cruz)');
    expect(screen.getByText('Chaco 01 Criollo Blanco')).toBeTruthy();
    expect(screen.getByText('Franco-Arenoso (Típico Chaco Central)')).toBeTruthy();
  });
});
