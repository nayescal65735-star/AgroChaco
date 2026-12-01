import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useSimulations } from '../context';
import { catalogService, mensajeErrorApi } from '../services/api';
import type {
  GranChacoZone,
  GranChacoZoneId,
  SoilInfo,
  SoilType,
  CornVariety,
  CornVarietyId,
  SimulationEngine,
  DroughtScenario,
  DroughtScenarioCatalogItem,
} from '../types';
import { Card } from '../components/common/Card';
import {
  Cpu,
  Layers,
  Network,
  Server,
  Sprout,
  Play,
  Grid,
  AlertCircle,
  Loader2,
  RefreshCw,
} from 'lucide-react';

function limitesDeSuelo(suelo: SoilInfo) {
  const min = suelo.wiltingPoint;
  const max = suelo.fieldCapacity;
  return {
    min,
    max,
    default: Number(((min + max) / 2).toFixed(2)),
  };
}

function humedadEnSuelo(suelo: SoilInfo, valor: number): boolean {
  if (!Number.isFinite(valor)) return false;
  return valor >= suelo.wiltingPoint && valor <= suelo.fieldCapacity;
}

function ajustarHumedadDeSuelo(suelo: SoilInfo, valor: number): number {
  const { min, max, default: def } = limitesDeSuelo(suelo);
  if (!Number.isFinite(valor)) return def;
  return Math.min(max, Math.max(min, Number(valor.toFixed(2))));
}

export function NewSimulation() {
  const { createSimulation } = useSimulations();
  const navigate = useNavigate();
  const isMountedRef = useRef(true);

  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [departments, setDepartments] = useState<string[]>([]);
  const [zones, setZones] = useState<GranChacoZone[]>([]);
  const [soils, setSoils] = useState<SoilInfo[]>([]);
  const [varieties, setVarieties] = useState<CornVariety[]>([]);
  const [scenarios, setScenarios] = useState<DroughtScenarioCatalogItem[]>([]);
  const [zonesLoading, setZonesLoading] = useState(false);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // Form states
  const [name, setName] = useState('Simulación Sequía Gran Chaco 2026');
  const [department, setDepartment] = useState<string>('');
  const [zone, setZone] = useState<GranChacoZoneId | ''>('');
  const [soilType, setSoilType] = useState<SoilType | ''>('');
  const [cornVariety, setCornVariety] = useState<CornVarietyId | ''>('');
  const [plantingDate, setPlantingDate] = useState('2026-11-15');
  const [simulationDays, setSimulationDays] = useState(120);
  const [initialMoisture, setInitialMoisture] = useState(16.0);
  const [droughtScenario, setDroughtScenario] = useState<DroughtScenario | ''>('');

  // Grid config
  const [gridRows, setGridRows] = useState(200);
  const [gridCols, setGridCols] = useState(200);
  const [cellSize, setCellSize] = useState(50);

  // HPC config
  const [engine, setEngine] = useState<SimulationEngine>('hibrido');
  const [openmpThreads, setOpenmpThreads] = useState(2);
  const [mpiProcesses, setMpiProcesses] = useState(3);
  const [nodesCount, setNodesCount] = useState(3);

  const loadCatalogs = useCallback(async () => {
    setCatalogLoading(true);
    setCatalogError(null);
    try {
      const [zonesRes, soilsRes, varietiesRes, scenariosRes] = await Promise.all([
        catalogService.getZones(),
        catalogService.getSoils(),
        catalogService.getVarieties(),
        catalogService.getScenarios(),
      ]);

      if (!isMountedRef.current) return;

      const loadedZones = zonesRes.zones ?? [];
      const loadedDepartments =
        zonesRes.departments && zonesRes.departments.length > 0
          ? zonesRes.departments
          : Array.from(new Set(loadedZones.map((z) => z.department)));
      const loadedSoils = soilsRes.soils ?? [];
      const loadedVarieties = varietiesRes.varieties ?? [];
      const loadedScenarios = scenariosRes.scenarios ?? [];

      setZones(loadedZones);
      setDepartments(loadedDepartments);
      setSoils(loadedSoils);
      setVarieties(loadedVarieties);
      setScenarios(loadedScenarios);

      const defaultZone =
        loadedZones.find((z) => z.id === 'villamontes') ?? loadedZones[0];
      if (defaultZone) {
        setDepartment(defaultZone.department);
        setZone(defaultZone.id);
      } else {
        setDepartment(loadedDepartments[0] ?? '');
        setZone('');
      }

      const defaultSoil =
        loadedSoils.find((s) => s.id === 'franco_arenoso') ?? loadedSoils[0];
      if (defaultSoil) {
        setSoilType(defaultSoil.id);
        setInitialMoisture(ajustarHumedadDeSuelo(defaultSoil, 16.0));
      } else {
        setSoilType('');
      }

      const defaultVariety =
        loadedVarieties.find((v) => v.id === 'chaco_01_criollo') ?? loadedVarieties[0];
      setCornVariety(defaultVariety ? defaultVariety.id : '');

      const defaultScenario =
        loadedScenarios.find((s) => s.id === 'extremo_ssp585') ?? loadedScenarios[0];
      setDroughtScenario(defaultScenario ? defaultScenario.id : '');
    } catch (error) {
      if (!isMountedRef.current) return;
      setCatalogError(
        mensajeErrorApi(
          error,
          'No se pudieron cargar los catálogos agrícolas desde PostgreSQL.'
        )
      );
    } finally {
      if (isMountedRef.current) {
        setCatalogLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    void loadCatalogs();
    return () => {
      isMountedRef.current = false;
    };
  }, [loadCatalogs]);

  const zonesForDepartment = useMemo(
    () =>
      department
        ? zones.filter((z) => z.department === department)
        : zones,
    [zones, department]
  );

  const selectedZone = useMemo(
    () => zonesForDepartment.find((z) => z.id === zone) ?? zonesForDepartment[0],
    [zonesForDepartment, zone]
  );

  const selectedSoil = useMemo(
    () => soils.find((s) => s.id === soilType) ?? soils[0],
    [soils, soilType]
  );

  const limitesHumedad = useMemo(
    () => (selectedSoil ? limitesDeSuelo(selectedSoil) : { min: 0, max: 100, default: 16 }),
    [selectedSoil]
  );

  const handleDepartmentChange = async (nuevoDepartamento: string) => {
    setDepartment(nuevoDepartamento);
    setSubmitError(null);
    setZonesLoading(true);
    try {
      const resp = await catalogService.getZones(nuevoDepartamento);
      if (!isMountedRef.current) return;
      const filtradas = (resp.zones ?? []).filter(
        (z) => z.department === nuevoDepartamento
      );
      if (filtradas.length > 0) {
        setZones((prev) => {
          const otras = prev.filter((z) => z.department !== nuevoDepartamento);
          return [...otras, ...filtradas];
        });
        setZone(filtradas[0].id);
      } else {
        setZone('');
      }
    } catch (error) {
      if (!isMountedRef.current) return;
      setSubmitError(
        mensajeErrorApi(
          error,
          'No se pudieron consultar las zonas geográficas del departamento.'
        )
      );
    } finally {
      if (isMountedRef.current) {
        setZonesLoading(false);
      }
    }
  };

  // Heuristic local estimate; not a measured benchmark
  const totalCells = gridRows * gridCols;
  const totalHectaresSimulated = ((totalCells * (cellSize * cellSize)) / 10000).toFixed(0);

  const calculateEstimate = () => {
    const baseSequentialSeconds = Math.max(30, (totalCells / 40000) * (simulationDays / 120) * 320);
    let speedup = 1.0;

    if (engine === 'openmp') {
      speedup = Number((openmpThreads * 0.88).toFixed(2));
    } else if (engine === 'mpi') {
      speedup = Number((mpiProcesses * 0.84).toFixed(2));
    } else if (engine === 'hibrido') {
      speedup = Number((mpiProcesses * openmpThreads * 0.85).toFixed(2));
    }

    const estimatedTime = (baseSequentialSeconds / speedup).toFixed(1);
    const efficiency = ((speedup / (engine === 'secuencial' ? 1 : engine === 'openmp' ? openmpThreads : engine === 'mpi' ? mpiProcesses : mpiProcesses * openmpThreads)) * 100).toFixed(1);

    return { estimatedTime, speedup, efficiency, baseSequentialSeconds: baseSequentialSeconds.toFixed(1) };
  };

  const est = calculateEstimate();

  const catalogsEmpty =
    !catalogLoading &&
    !catalogError &&
    (zones.length === 0 ||
      soils.length === 0 ||
      varieties.length === 0 ||
      scenarios.length === 0);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (isSubmitting || catalogLoading || catalogError || catalogsEmpty) return;

    if (!selectedZone || !selectedSoil || !cornVariety || !droughtScenario) {
      setSubmitError('Seleccione valores válidos en todos los catálogos activos.');
      return;
    }

    if (!humedadEnSuelo(selectedSoil, initialMoisture)) {
      setSubmitError(
        `La humedad inicial debe estar entre ${limitesHumedad.min}% y ${limitesHumedad.max}% para ${selectedSoil.label}.`
      );
      return;
    }

    setIsSubmitting(true);
    setSubmitError(null);

    try {
      const simulationId = await createSimulation({
        name,
        zone: selectedZone.id,
        zoneName: selectedZone.name,
        department: selectedZone.department,
        soilType: selectedSoil.id,
        cornVariety,
        plantingDate,
        simulationDays,
        gridConfig: {
          rows: gridRows,
          cols: gridCols,
          cellSizeMeters: cellSize,
        },
        initialMoisturePercent: initialMoisture,
        droughtScenario,
        engine,
        openmpThreads:
          engine === 'openmp' || engine === 'hibrido'
            ? openmpThreads
            : undefined,
        mpiProcesses:
          engine === 'mpi' || engine === 'hibrido'
            ? mpiProcesses
            : undefined,
        nodesCount:
          engine === 'mpi' || engine === 'hibrido'
            ? nodesCount
            : 1,
      });

      navigate('/ejecucion', {
        state: { autoExecuteId: simulationId },
      });
    } catch (error) {
      console.error('Error al crear la simulación:', error);

      setSubmitError(
        mensajeErrorApi(
          error,
          'No se pudo crear la simulación. Compruebe la conexión con el backend.'
        )
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  if (catalogLoading) {
    return (
      <div>
        <div className="page-header">
          <div>
            <h1 className="page-title">Configuración de Nueva Simulación HPC</h1>
            <p className="page-description">
              Cargando catálogos agrícolas y geográficos desde FastAPI y PostgreSQL...
            </p>
          </div>
        </div>
        <Card title="Catálogos Agrícolas">
          <div
            role="status"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.75rem',
              padding: '1.25rem 0',
              color: 'var(--text-secondary)',
            }}
          >
            <Loader2 size={20} className="animate-spin" />
            <span>Consultando zonas, tipos de suelo, variedades y escenarios en PostgreSQL...</span>
          </div>
        </Card>
      </div>
    );
  }

  if (catalogError) {
    return (
      <div>
        <div className="page-header">
          <div>
            <h1 className="page-title">Configuración de Nueva Simulación HPC</h1>
          </div>
        </div>
        <Card title="Error al cargar catálogos">
          <div
            role="alert"
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: '0.75rem',
              padding: '1rem',
              borderRadius: 'var(--radius-md)',
              background: '#fef2f2',
              border: '1px solid #fecaca',
              color: 'var(--status-danger)',
              marginBottom: '1rem',
            }}
          >
            <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
            <span>{catalogError}</span>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void loadCatalogs()}
          >
            <RefreshCw size={16} />
            <span>Reintentar carga de catálogos</span>
          </button>
        </Card>
      </div>
    );
  }

  if (catalogsEmpty) {
    return (
      <div>
        <div className="page-header">
          <div>
            <h1 className="page-title">Configuración de Nueva Simulación HPC</h1>
          </div>
        </div>
        <Card title="Catálogos no disponibles">
          <div
            role="status"
            style={{
              padding: '1rem',
              borderRadius: 'var(--radius-md)',
              background: 'var(--bg-main)',
              color: 'var(--text-secondary)',
              marginBottom: '1rem',
            }}
          >
            No hay catálogos agrícolas activos registrados en PostgreSQL para configurar una simulación.
          </div>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => void loadCatalogs()}
          >
            <RefreshCw size={16} />
            <span>Actualizar catálogos</span>
          </button>
        </Card>
      </div>
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Configuración de Nueva Simulación HPC</h1>
          <p className="page-description">
            Defina la parametriza hidrológica, el dominio espacial y la arquitectura de paralelización para la
            campaña agrícola.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit}>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(min(360px, 100%), 1fr))',
            gap: '1.5rem',
            marginBottom: '1.5rem',
          }}
        >
          {/* Section 1: Gran Chaco Agroclimatic Parameters */}
          <Card
            title={
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Sprout size={20} color="var(--agri-green)" />
                <span>1. Parámetros del Cultivo y Suelo Chaqueño</span>
              </div>
            }
            subtitle="Catálogos activos consultados desde PostgreSQL para Zea mays en el Chaco boliviano"
          >
            <div className="form-group">
              <label className="form-label" htmlFor="sim-name">Nombre de la Corrida Experimental</label>
              <input
                id="sim-name"
                type="text"
                className="form-input"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
              <div className="form-group">
                <label className="form-label" htmlFor="sim-department">Departamento</label>
                <select
                  id="sim-department"
                  className="form-select"
                  value={department}
                  onChange={(e) => void handleDepartmentChange(e.target.value)}
                >
                  {departments.map((dept) => (
                    <option key={dept} value={dept}>
                      {dept}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="sim-zone">Zona Geográfica (Municipio)</label>
                <select
                  id="sim-zone"
                  className="form-select"
                  value={selectedZone?.id ?? ''}
                  disabled={zonesLoading || zonesForDepartment.length === 0}
                  onChange={(e) => setZone(e.target.value as GranChacoZoneId)}
                >
                  {zonesForDepartment.length === 0 ? (
                    <option value="">Sin zonas activas en el departamento</option>
                  ) : (
                    zonesForDepartment.map((z) => (
                      <option key={z.id} value={z.id}>
                        {z.name} ({z.department}) - Riesgo ref. {z.currentRisk}
                      </option>
                    ))
                  )}
                </select>
              </div>
            </div>
            <span className="form-hint" style={{ display: 'block', marginBottom: '0.75rem' }}>
              Coordenadas, lluvia anual, temperatura base y riesgo son parámetros referenciales almacenados en PostgreSQL.
            </span>

            <div className="form-group">
              <label className="form-label" htmlFor="sim-soil">Tipo de Suelo</label>
              <select
                id="sim-soil"
                className="form-select"
                value={selectedSoil?.id ?? ''}
                onChange={(e) => {
                  const nuevoId = e.target.value as SoilType;
                  const nuevoSuelo = soils.find((s) => s.id === nuevoId);
                  setSoilType(nuevoId);
                  if (nuevoSuelo) {
                    setInitialMoisture(
                      ajustarHumedadDeSuelo(nuevoSuelo, initialMoisture)
                    );
                  }
                }}
              >
                {soils.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
              <span className="form-hint">
                Los tipos de suelo están disponibles de forma independiente para cualquier zona del Gran Chaco.
              </span>
            </div>

            {/* Dynamic Soil detail banner */}
            {selectedSoil && (
              <div
                style={{
                  padding: '0.75rem',
                  borderRadius: 'var(--radius-md)',
                  background: 'var(--bg-main)',
                  fontSize: '0.8rem',
                  color: 'var(--text-secondary)',
                  marginBottom: '1rem',
                }}
              >
                <strong>Propiedades hídricas del suelo:</strong> Capacidad de Campo: {selectedSoil.fieldCapacity}% • Punto de Marchitez: {selectedSoil.wiltingPoint}% • Agua Útil: {selectedSoil.availableWaterMmPerM} mm/m.
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
              <div className="form-group">
                <label className="form-label" htmlFor="sim-variety">Variedad de Maíz</label>
                <select
                  id="sim-variety"
                  className="form-select"
                  value={cornVariety}
                  onChange={(e) => setCornVariety(e.target.value as CornVarietyId)}
                >
                  {varieties.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.name} ({v.cycleDays} días, rinde {v.potentialYieldTnHa} tn/ha)
                    </option>
                  ))}
                </select>
                <span className="form-hint">
                  Define duración de ciclo y rendimiento potencial; disponible para cualquier zona sin restricción exclusiva.
                </span>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="sim-initial-moisture">
                  Humedad Inicial del Suelo (%)
                </label>
                <input
                  id="sim-initial-moisture"
                  type="number"
                  step="0.01"
                  min={limitesHumedad.min}
                  max={limitesHumedad.max}
                  className="form-input"
                  value={initialMoisture}
                  onChange={(e) => setInitialMoisture(Number(e.target.value))}
                />
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                  Rango físico: {limitesHumedad.min}% – {limitesHumedad.max}%
                </div>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
              <div className="form-group">
                <label className="form-label" htmlFor="sim-date">Fecha de Siembra</label>
                <input
                  id="sim-date"
                  type="date"
                  className="form-input"
                  value={plantingDate}
                  onChange={(e) => setPlantingDate(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="sim-days">Horizonte Temporal (Días)</label>
                <input
                  id="sim-days"
                  type="number"
                  min="30"
                  max="150"
                  className="form-input"
                  value={simulationDays}
                  onChange={(e) => setSimulationDays(Number(e.target.value))}
                />
              </div>
            </div>
          </Card>

          {/* Section 2: Climate Scenario & Grid Discretization */}
          <Card
            title={
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Grid size={20} color="var(--navy)" />
                <span>2. Escenario Climático &amp; Malla Espacial</span>
              </div>
            }
            subtitle="Discretización bidimensional en diferencias finitas y forzamiento meteorológico"
          >
            <div className="form-group">
              <label className="form-label" htmlFor="sim-scenario">Escenario de Sequía y Proyección</label>
              <select
                id="sim-scenario"
                className="form-select"
                value={droughtScenario}
                onChange={(e) => setDroughtScenario(e.target.value as DroughtScenario)}
              >
                {scenarios.map((scenario) => (
                  <option key={scenario.id} value={scenario.id}>
                    {scenario.label}
                  </option>
                ))}
              </select>
              <span className="form-hint">
                El motor aplica un generador determinista sintético (sin series diarias SENAMHI ni salidas CMIP6 reales).
              </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '0.75rem' }}>
              <div className="form-group">
                <label className="form-label" htmlFor="sim-grid-rows">Filas (Y)</label>
                <input
                  id="sim-grid-rows"
                  type="number"
                  min="50"
                  max="1000"
                  step="50"
                  className="form-input"
                  value={gridRows}
                  onChange={(e) => setGridRows(Number(e.target.value))}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="sim-grid-cols">Columnas (X)</label>
                <input
                  id="sim-grid-cols"
                  type="number"
                  min="50"
                  max="1000"
                  step="50"
                  className="form-input"
                  value={gridCols}
                  onChange={(e) => setGridCols(Number(e.target.value))}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="sim-cell-size">Celda (m)</label>
                <input
                  id="sim-cell-size"
                  type="number"
                  min="10"
                  max="200"
                  step="10"
                  className="form-input"
                  value={cellSize}
                  onChange={(e) => setCellSize(Number(e.target.value))}
                />
              </div>
            </div>

            <div
              style={{
                padding: '0.85rem 1rem',
                borderRadius: 'var(--radius-md)',
                background: 'var(--soft-green)',
                color: 'var(--agri-green-dark)',
                fontSize: '0.85rem',
                marginTop: '1rem',
              }}
            >
              <div style={{ fontWeight: 700 }}>Resumen del Dominio Físico:</div>
              <div>
                • Celdas de cálculo: <strong>{totalCells.toLocaleString()} puntos</strong>
              </div>
              <div>
                • Extensión modelada: <strong>{totalHectaresSimulated} hectáreas</strong> ({gridRows * cellSize / 1000} km × {gridCols * cellSize / 1000} km)
              </div>
            </div>
          </Card>
        </div>

        {/* Section 3: Parallel & Distributed Architecture Selection */}
        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Server size={20} color="var(--gold)" />
              <span>3. Motor de Cómputo Paralelo (HPC)</span>
            </div>
          }
          subtitle="Seleccione el paradigma de aceleración: mono-hilo, memoria compartida, memoria distribuida o híbrido"
        >
          {/* Engine Selector Grid */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
              gap: '1rem',
              marginBottom: '1.5rem',
            }}
          >
            {/* Sequential */}
            <div
              style={{
                border: `2px solid ${engine === 'secuencial' ? 'var(--navy)' : 'var(--border-color)'}`,
                borderRadius: 'var(--radius-md)',
                padding: '1rem',
                background: engine === 'secuencial' ? '#f0f4f8' : 'var(--bg-card)',
                cursor: 'pointer',
                transition: 'all 0.15s ease',
              }}
              onClick={() => setEngine('secuencial')}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.5rem' }}>
                <Cpu size={20} color="var(--engine-sec)" />
                <span style={{ fontWeight: 700, color: 'var(--navy)' }}>Secuencial</span>
              </div>
              <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                Mono-núcleo clásico C/C++. Línea base de referencia científica ($T_1$).
              </p>
            </div>

            {/* OpenMP */}
            <div
              style={{
                border: `2px solid ${engine === 'openmp' ? 'var(--agri-green)' : 'var(--border-color)'}`,
                borderRadius: 'var(--radius-md)',
                padding: '1rem',
                background: engine === 'openmp' ? 'var(--soft-green)' : 'var(--bg-card)',
                cursor: 'pointer',
                transition: 'all 0.15s ease',
              }}
              onClick={() => setEngine('openmp')}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.5rem' }}>
                <Layers size={20} color="var(--agri-green)" />
                <span style={{ fontWeight: 700, color: 'var(--agri-green-dark)' }}>OpenMP</span>
              </div>
              <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                Memoria compartida multihilo. Paralelización de bucles de balance hídrico.
              </p>
            </div>

            {/* MPI */}
            <div
              style={{
                border: `2px solid ${engine === 'mpi' ? 'var(--engine-mpi)' : 'var(--border-color)'}`,
                borderRadius: 'var(--radius-md)',
                padding: '1rem',
                background: engine === 'mpi' ? '#f5f3ff' : 'var(--bg-card)',
                cursor: 'pointer',
                transition: 'all 0.15s ease',
              }}
              onClick={() => setEngine('mpi')}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.5rem' }}>
                <Network size={20} color="var(--engine-mpi)" />
                <span style={{ fontWeight: 700, color: 'var(--engine-mpi)' }}>MPI Distribuido</span>
              </div>
              <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                Paso de mensajes entre ranks. Descomposición de dominio 2D con intercambio de halos; los nodos efectivos se registran al ejecutar.
              </p>
            </div>

            {/* Hybrid */}
            <div
              style={{
                border: `2px solid ${engine === 'hibrido' ? 'var(--gold)' : 'var(--border-color)'}`,
                borderRadius: 'var(--radius-md)',
                padding: '1rem',
                background: engine === 'hibrido' ? '#fefce8' : 'var(--bg-card)',
                cursor: 'pointer',
                transition: 'all 0.15s ease',
              }}
              onClick={() => setEngine('hibrido')}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.5rem' }}>
                <Server size={20} color="var(--gold-dark)" />
                <span style={{ fontWeight: 700, color: 'var(--gold-dark)' }}>Híbrido (MPI + OMP)</span>
              </div>
              <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                Procesos MPI distribuidos en los nodos solicitados, con hilos OpenMP multinúcleo por proceso.
              </p>
            </div>
          </div>

          {/* Engine Parameters Controls */}
          {engine !== 'secuencial' && (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                gap: '1rem',
                padding: '1.25rem',
                background: 'var(--bg-main)',
                borderRadius: 'var(--radius-md)',
                marginBottom: '1.5rem',
              }}
            >
              {(engine === 'openmp' || engine === 'hibrido') && (
                <div className="form-group" style={{ margin: 0 }}>
                  <label className="form-label" htmlFor="sim-threads">
                    Hilos OpenMP por Proceso
                  </label>
                  <select
                    id="sim-threads"
                    className="form-select"
                    value={openmpThreads}
                    onChange={(e) => setOpenmpThreads(Number(e.target.value))}
                  >
                    <option value={2}>2 hilos (dual core)</option>
                    <option value={4}>4 hilos (quad core)</option>
                    <option value={8}>8 hilos (octa core)</option>
                    <option value={16}>16 hilos (high-throughput)</option>
                  </select>
                </div>
              )}

              {(engine === 'mpi' || engine === 'hibrido') && (
                <>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label className="form-label" htmlFor="sim-procs">
                      Procesos MPI (Ranks)
                    </label>
                    <select
                      id="sim-procs"
                      className="form-select"
                      value={mpiProcesses}
                      onChange={(e) => setMpiProcesses(Number(e.target.value))}
                    >
                      <option value={2}>2 procesos</option>
                      <option value={3}>3 procesos</option>
                      <option value={4}>4 procesos</option>
                      <option value={8}>8 procesos</option>
                      <option value={16}>16 procesos</option>
                    </select>
                  </div>

                  <div className="form-group" style={{ margin: 0 }}>
                    <label className="form-label" htmlFor="sim-nodes">
                      Nodos solicitados
                    </label>
                    <select
                      id="sim-nodes"
                      className="form-select"
                      value={nodesCount}
                      onChange={(e) => setNodesCount(Number(e.target.value))}
                    >
                      <option value={1}>1 nodo</option>
                      <option value={2}>2 nodos</option>
                      <option value={3}>3 nodos</option>
                      <option value={4}>4 nodos</option>
                    </select>
                    <span className="form-hint">
                      Estos son nodos solicitados, no observados. La ejecución depende de los recursos del backend; el clúster del laboratorio dispone de tres nodos virtuales alojados en una máquina física.
                    </span>
                  </div>
                </>
              )}
            </div>
          )}

          {/* Performance Projection Box */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '1.25rem 1.5rem',
              borderRadius: 'var(--radius-md)',
              background: 'linear-gradient(135deg, var(--navy) 0%, var(--navy-dark) 100%)',
              color: '#ffffff',
              flexWrap: 'wrap',
              gap: '1rem',
            }}
          >
            <div>
              <div style={{ fontSize: '0.78rem', color: 'var(--gold)', textTransform: 'uppercase', fontWeight: 700 }}>
                Proyección heurística (DEMO, no medida)
              </div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700, marginTop: '0.2rem' }}>
                Tiempo orientativo: ~{est.estimatedTime}s{' '}
                <span style={{ fontSize: '0.85rem', color: '#94a3b8', fontWeight: 400 }}>
                  (referencia local: {est.baseSequentialSeconds}s)
                </span>
              </div>
              <div style={{ fontSize: '0.8rem', color: '#cbd5e1', marginTop: '0.2rem' }}>
                Aceleración estimada: <strong>{est.speedup}×</strong> • Eficiencia estimada: <strong>{est.efficiency}%</strong>
              </div>
              <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: '0.25rem' }}>
                Regla local simple; no proviene de benchmarks ni de ejecuciones de PostgreSQL.
              </div>
            </div>

            {submitError && (
              <div role="alert" className="error-message">
                {submitError}
              </div>
            )}

            <button
              type="submit"
              disabled={isSubmitting}
              className="btn btn-primary btn-lg"
              style={{
                background: 'var(--agri-green-light)',
                boxShadow: '0 4px 14px rgba(47, 107, 79, 0.4)',
              }}
            >
              <Play size={20} fill="#ffffff" />
              {isSubmitting
                ? 'Creando simulación...'
                : 'Lanzar Simulación HPC'}
            </button>

          </div>
        </Card>
      </form>
    </div>
  );
}
