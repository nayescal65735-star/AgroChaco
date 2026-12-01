import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import type {
  CornVariety,
  DroughtScenarioCatalogItem,
  GranChacoZone,
  SoilInfo,
} from '../src/types';

const ZONES: GranChacoZone[] = [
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
];

const SOILS: SoilInfo[] = [
  {
    id: 'franco_arenoso',
    label: 'Franco-Arenoso (Típico Chaco Central)',
    fieldCapacity: 18.5,
    wiltingPoint: 8.2,
    availableWaterMmPerM: 103,
  },
  {
    id: 'arenoso',
    label: 'Arenoso (Dunas paleo eólicas de Charagua)',
    fieldCapacity: 12.0,
    wiltingPoint: 4.8,
    availableWaterMmPerM: 72,
  },
];

const VARIETIES: CornVariety[] = [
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
];

const SCENARIOS: DroughtScenarioCatalogItem[] = [
  {
    id: 'historico',
    label: 'Histórico base referencial (modelo sintético determinista)',
    description: 'Sin perturbación',
    tempModifierC: 0,
    rainMultiplier: 1,
    et0Multiplier: 1,
  },
  {
    id: 'extremo_ssp585',
    label: 'Sequía severa tipo SSP5-8.5 (+3.2 °C, lluvia ×0.45)',
    description: 'Perturbación severa',
    tempModifierC: 3.2,
    rainMultiplier: 0.45,
    et0Multiplier: 1.25,
  },
];

const mocks = vi.hoisted(() => ({
  createSimulation: vi.fn(),
  navigate: vi.fn(),
  getZones: vi.fn(),
  getSoils: vi.fn(),
  getVarieties: vi.fn(),
  getScenarios: vi.fn(),
}));

vi.mock('../src/context', () => ({
  useSimulations: () => ({
    createSimulation: mocks.createSimulation,
    simulations: [],
  }),
}));

vi.mock('../src/services/api', () => ({
  mensajeErrorApi: (error: unknown, fallback: string) =>
    error instanceof Error && error.message ? error.message : fallback,
  catalogService: {
    getZones: mocks.getZones,
    getSoils: mocks.getSoils,
    getVarieties: mocks.getVarieties,
    getScenarios: mocks.getScenarios,
  },
}));

vi.mock('react-router-dom', async () => {
  const real = await vi.importActual<typeof import('react-router-dom')>(
    'react-router-dom'
  );
  return { ...real, useNavigate: () => mocks.navigate };
});

import { NewSimulation } from '../src/pages/NewSimulation';

function configurarCatalogosCompletos() {
  mocks.getZones.mockImplementation(async (dept?: string) => ({
    total: dept ? ZONES.filter((z) => z.department === dept).length : ZONES.length,
    departments: ['Chuquisaca', 'Santa Cruz', 'Tarija'],
    zones: dept ? ZONES.filter((z) => z.department === dept) : ZONES,
  }));
  mocks.getSoils.mockResolvedValue({ total: SOILS.length, soils: SOILS });
  mocks.getVarieties.mockResolvedValue({
    total: VARIETIES.length,
    varieties: VARIETIES,
  });
  mocks.getScenarios.mockResolvedValue({
    total: SCENARIOS.length,
    scenarios: SCENARIOS,
  });
}

describe('Fases 38G-38H: Integración dinámica de catálogos PostgreSQL en Nueva Simulación', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.createSimulation.mockResolvedValue('SIM-NEW-38GH');
  });

  afterEach(() => {
    cleanup();
  });

  it('muestra error explícito sin respaldo ficticio cuando falla la API y permite reintentar', async () => {
    mocks.getZones.mockRejectedValueOnce(new Error('PostgreSQL no disponible'));
    mocks.getSoils.mockResolvedValue({ total: SOILS.length, soils: SOILS });
    mocks.getVarieties.mockResolvedValue({ total: VARIETIES.length, varieties: VARIETIES });
    mocks.getScenarios.mockResolvedValue({ total: SCENARIOS.length, scenarios: SCENARIOS });

    render(
      <MemoryRouter>
        <NewSimulation />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('PostgreSQL no disponible');
    });
    expect(screen.queryByLabelText('Zona Geográfica (Municipio)')).toBeNull();

    configurarCatalogosCompletos();
    fireEvent.click(screen.getByRole('button', { name: /Reintentar carga de catálogos/i }));

    expect(await screen.findByLabelText('Zona Geográfica (Municipio)')).toBeTruthy();
  });

  it('muestra estado vacío cuando PostgreSQL devuelve catálogos vacíos', async () => {
    mocks.getZones.mockResolvedValue({ total: 0, departments: [], zones: [] });
    mocks.getSoils.mockResolvedValue({ total: 0, soils: [] });
    mocks.getVarieties.mockResolvedValue({ total: 0, varieties: [] });
    mocks.getScenarios.mockResolvedValue({ total: 0, scenarios: [] });

    render(
      <MemoryRouter>
        <NewSimulation />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole('status').textContent).toContain(
        'No hay catálogos agrícolas activos'
      );
    });
    expect(screen.queryByRole('button', { name: /Lanzar Simulación HPC/i })).toBeNull();
  });

  it('filtra zonas geográficas por departamento y envía las cuatro modalidades HPC', async () => {
    configurarCatalogosCompletos();

    render(
      <MemoryRouter>
        <NewSimulation />
      </MemoryRouter>
    );

    const deptSelect = (await screen.findByLabelText('Departamento')) as HTMLSelectElement;
    const zoneSelect = screen.getByLabelText('Zona Geográfica (Municipio)') as HTMLSelectElement;

    expect(deptSelect.value).toBe('Tarija');
    expect(zoneSelect.value).toBe('villamontes');

    // Cambiar a Santa Cruz consulta y actualiza zonas dependientes
    fireEvent.change(deptSelect, { target: { value: 'Santa Cruz' } });
    await waitFor(() => {
      expect(mocks.getZones).toHaveBeenCalledWith('Santa Cruz');
      expect(zoneSelect.value).toBe('charagua');
    });

    const opcionesZona = Array.from(zoneSelect.querySelectorAll('option')).map(
      (o) => o.textContent
    );
    expect(opcionesZona.every((t) => t?.includes('Santa Cruz'))).toBe(true);
    expect(
      screen.getByText(/disponibles de forma independiente para cualquier zona/i)
    ).toBeTruthy();

    // Probar envío en las 4 modalidades de ejecución
    const form = deptSelect.closest('form')!;

    // 1. Secuencial
    fireEvent.click(screen.getByText('Secuencial'));
    fireEvent.submit(form);
    await waitFor(() => {
      expect(mocks.createSimulation).toHaveBeenLastCalledWith(
        expect.objectContaining({
          zone: 'charagua',
          department: 'Santa Cruz',
          engine: 'secuencial',
        })
      );
    });

    // 2. OpenMP
    fireEvent.click(screen.getByText('OpenMP'));
    fireEvent.submit(form);
    await waitFor(() => {
      expect(mocks.createSimulation).toHaveBeenLastCalledWith(
        expect.objectContaining({
          engine: 'openmp',
          openmpThreads: 2,
        })
      );
    });

    // 3. MPI Distribuido
    fireEvent.click(screen.getByText('MPI Distribuido'));
    fireEvent.submit(form);
    await waitFor(() => {
      expect(mocks.createSimulation).toHaveBeenLastCalledWith(
        expect.objectContaining({
          engine: 'mpi',
          mpiProcesses: 3,
          nodesCount: 3,
        })
      );
    });

    // 4. Híbrido (MPI + OMP)
    fireEvent.click(screen.getByText('Híbrido (MPI + OMP)'));
    fireEvent.submit(form);
    await waitFor(() => {
      expect(mocks.createSimulation).toHaveBeenLastCalledWith(
        expect.objectContaining({
          engine: 'hibrido',
          openmpThreads: 2,
          mpiProcesses: 3,
          nodesCount: 3,
        })
      );
    });
  });
});
