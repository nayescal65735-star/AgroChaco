import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useSimulations } from '../context';
import { simulationService } from '../services/api';
import {
  SOIL_INFOS,
  scenarioLabel,
  soilLabel,
  varietyLabel,
} from '../services/mockData';
import { Card } from '../components/common/Card';
import { HpcResources } from '../components/common/HpcResources';
import { StatCard } from '../components/common/StatCard';
import {
  formatEfficiency,
  formatSpeedup,
} from '../utils/performanceMetrics';
import {
  buildPhenologicalStages,
  describeSpatialBlock,
  describeSpatialGrid,
  formatFixed,
  getSparseDayTicks,
  REFERENCE_PHENOLOGICAL_STAGES,
  summarizeExecutionEnvironment,
} from '../utils/executionPresentation';
import type { SpatialCell, TimelineDataPoint } from '../types';
import {
  Droplets,
  Wheat,
  Activity,
  Layers,
  FileSpreadsheet,
  FileCode,
} from 'lucide-react';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Bar,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
  ReferenceLine,
} from 'recharts';

function descargarArchivo(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = filename;
  document.body.appendChild(enlace);

  try {
    enlace.click();
  } finally {
    document.body.removeChild(enlace);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

function mensajeErrorExportacion(error: unknown, formato: string): string {
  const detalle = error instanceof Error && error.message ? ` ${error.message}` : '';
  return `No se pudo exportar ${formato}. Verifique que la simulación exista y que el backend esté disponible.${detalle}`;
}

function formatearMm(valor: number | null | undefined): string {
  return valor == null ? 'No disponible' : `${formatFixed(valor, 3)} mm`;
}

export function Results() {
  const { simulations, activeSimulation, setActiveSimulationId } = useSimulations();
  const navigate = useNavigate();
  const [selectedCell, setSelectedCell] = useState<SpatialCell | null>(null);
  const [exportando, setExportando] = useState<'json' | 'csv' | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [waterRowsVisible, setWaterRowsVisible] = useState(20);
  const exportandoRef = useRef(false);

  const currentSim = activeSimulation || simulations[0];

  const soilInfo = currentSim
    ? SOIL_INFOS.find((soil) => soil.id === currentSim.config.soilType)
    : undefined;

  const peakStressPoint = currentSim?.timelineData.reduce<TimelineDataPoint | null>(
    (peak, point) => (!peak || point.cwsi > peak.cwsi ? point : peak),
    null
  );

  if (!currentSim) {
    return (
      <div className="card" style={{ textAlign: 'center', padding: '3rem' }}>
        <h2>No hay resultados disponibles</h2>
        <p style={{ color: 'var(--text-muted)' }}>Ejecute una simulación para visualizar resultados científicos.</p>
      </div>
    );
  }

  const entornoResumen = summarizeExecutionEnvironment(currentSim.executionEnvironment);
  const spatialInfo = describeSpatialGrid(
    currentSim.config.gridConfig,
    currentSim.spatialGrid
  );
  const spatialBlock = selectedCell
    ? describeSpatialBlock(selectedCell, currentSim.config.gridConfig, spatialInfo)
    : null;
  const phenologicalStages = buildPhenologicalStages(currentSim.timelineData);
  const stageCards =
    phenologicalStages.length > 0
      ? phenologicalStages
      : REFERENCE_PHENOLOGICAL_STAGES;
  const usesReferenceStages = phenologicalStages.length === 0;
  const waterBalanceRows = currentSim.timelineData.filter(
    (point) => point.waterBalance
  );
  const visibleWaterRows = waterBalanceRows.slice(0, waterRowsVisible);
  const xTicks = getSparseDayTicks(currentSim.timelineData);
  const rendimientoTexto =
    currentSim.speedup === undefined || currentSim.efficiency === undefined
      ? 'Pendiente de ejecución'
      : currentSim.speedup === null || currentSim.efficiency === null
        ? 'N/D: ejecución sin referencia secuencial comparable'
        : `Speedup: ${formatSpeedup(currentSim.speedup)} · Eficiencia: ${formatEfficiency(
            currentSim.efficiency,
            currentSim.speedup
          )}`;
  const referenciaTexto = currentSim.referenceSimulationId
    ? ` · Ref: ${currentSim.referenceSimulationId}`
    : '';
  const performanceSubtext = `${rendimientoTexto}${referenciaTexto}${currentSim.executionEnvironment ? ` · ${entornoResumen.modeLabel}` : ''}`;

  const handleExport = async (formato: 'json' | 'csv') => {
    if (exportandoRef.current || !currentSim) return;

    exportandoRef.current = true;
    setExportando(formato);
    setExportError(null);

    try {
      const resultado =
        formato === 'json'
          ? await simulationService.exportJson(currentSim.id)
          : await simulationService.exportCsv(currentSim.id);
      descargarArchivo(resultado.blob, resultado.filename);
    } catch (error) {
      setExportError(
        mensajeErrorExportacion(error, formato === 'json' ? 'el JSON' : 'el CSV')
      );
    } finally {
      exportandoRef.current = false;
      setExportando(null);
    }
  };

  const getCellColor = (cwsi: number) => {
    if (cwsi >= 0.7) return '#dc2626'; // Crítico
    if (cwsi >= 0.5) return '#ea580c'; // Severo
    if (cwsi >= 0.3) return '#d97706'; // Moderado
    return '#16a34a'; // Óptimo
  };

  return (
    <div>
      {/* Page Header & Selector */}
      <div className="page-header">
        <div>
          <h1 className="page-title">Resultados &amp; Análisis Hidrológico</h1>
          <p className="page-description">
            Evaluación agronómica del déficit hídrico, impacto en rendimiento y balance hídrico temporal en el Chaco. Los índices CWSI son calculados por el modelo y no constituyen mediciones de campo.
          </p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
          <select
            className="form-select"
            value={currentSim.id}
            onChange={(e) => {
              setActiveSimulationId(e.target.value);
              setWaterRowsVisible(20);
              setSelectedCell(null);
            }}
            style={{ width: 'auto', fontWeight: 600 }}
          >
            {simulations.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id}: {s.config.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => void handleExport('csv')}
            disabled={exportando !== null}
          >
            {exportando === 'csv' ? (
              'Exportando CSV...'
            ) : (
              <>
                <FileSpreadsheet size={16} />
                Exportar CSV
              </>
            )}
          </button>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => void handleExport('json')}
            disabled={exportando !== null}
          >
            {exportando === 'json' ? (
              'Exportando JSON...'
            ) : (
              <>
                <FileCode size={16} />
                Exportar JSON
              </>
            )}
          </button>
        </div>

        {exportError && (
          <div
            role="alert"
            style={{
              flexBasis: '100%',
              padding: '0.75rem 1rem',
              borderRadius: 'var(--radius-sm)',
              background: '#fee2e2',
              color: '#991b1b',
              fontSize: '0.85rem',
            }}
          >
            {exportError}
          </div>
        )}
      </div>

      {/* KPI Cards of the Simulation */}
      <div className="stats-grid">
        <StatCard
          label="Rendimiento Estimado"
          value={currentSim.estimatedYieldTnHa != null ? `${formatFixed(currentSim.estimatedYieldTnHa, 2)} tn/ha` : 'Pendiente'}
          subtext={
            currentSim.yieldLossPercent != null
              ? `Pérdida del ${formatFixed(currentSim.yieldLossPercent, 1)}% vs potencial${
                  currentSim.nominalYieldTnHa != null
                    ? ` (${currentSim.nominalYieldTnHa} tn/ha)`
                    : ''
                }`
              : 'Requiere ejecutar el motor C++'
          }
          icon={<Wheat size={24} />}
          variant="danger"
        />
        <StatCard
          label="Déficit Hídrico Acumulado"
          value={currentSim.waterDeficitMm != null ? `${formatFixed(currentSim.waterDeficitMm, 1)} mm` : 'Pendiente'}
          subtext="Lámina de agua no satisfecha en ciclo"
          icon={<Droplets size={24} />}
          variant="agri"
        />
        <StatCard
          label="Estrés Hídrico Medio (CWSI)"
          value={currentSim.averageCWSI != null ? formatFixed(currentSim.averageCWSI, 3) : 'Pendiente'}
          subtext="Calculado por el modelo; no es una medición de campo"
          icon={<Activity size={24} />}
          variant="gold"
        />
        <StatCard
          label="Tiempo de Cómputo HPC"
          value={currentSim.executionTimeSeconds != null ? `${formatFixed(currentSim.executionTimeSeconds, 3)}s` : 'Pendiente'}
          subtext={performanceSubtext}
          icon={<Layers size={24} />}
          variant="default"
        />
      </div>

      <HpcResources
        environment={currentSim.executionEnvironment}
        executionResources={currentSim.executionResources}
      />

      {/* Main Hydrological Timeline Chart */}
      <Card
        className="mb-6"
        title={
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Activity size={20} color="var(--agri-green)" />
            <span>Balance Hídrico Temporal FAO-56 (ETa vs ETc y Precipitación)</span>
          </div>
        }
        subtitle={`Evolución de evapotranspiración potencial vs real, humedad del suelo y lluvias durante los ${currentSim.config.simulationDays} días de cultivo`}
      >
        {currentSim.timelineData.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '3rem 1rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-md)', margin: '1rem 0' }}>
            <Activity size={36} color="var(--text-muted)" style={{ marginBottom: '0.75rem' }} />
            <h3 style={{ fontSize: '1.05rem', color: 'var(--navy)', marginBottom: '0.5rem' }}>
              Sin datos temporales registrados
            </h3>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', maxWidth: '500px', margin: '0 auto 1.25rem' }}>
              {currentSim.status === 'completed'
                ? 'Esta corrida no contiene puntos temporales detallados en su archivo de resultados.'
                : `Esta simulación se encuentra en estado "${currentSim.status}". Para visualizar la curva hidrológica diaria, inicie la ejecución con el motor C++.`}
            </p>
            {currentSim.status !== 'completed' && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => {
                  setActiveSimulationId(currentSim.id);
                  navigate('/ejecucion');
                }}
              >
                Ir a Ejecutar Simulación
              </button>
            )}
          </div>
        ) : (
          <div style={{ height: '360px', width: '100%', marginTop: '0.5rem' }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={currentSim.timelineData} margin={{ top: 15, right: 20, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="day"
                  ticks={xTicks}
                  interval={0}
                  tick={{ fontSize: 11 }}
                  label={{ value: 'Día desde la Siembra', position: 'insideBottom', offset: -10, fontSize: 12 }}
                />
                <YAxis
                  yAxisId="left"
                  label={{ value: 'Lámina (mm/día)', angle: -90, position: 'insideLeft', fontSize: 12 }}
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  domain={[0, 30]}
                  label={{ value: 'Humedad Suelo (%)', angle: 90, position: 'insideRight', fontSize: 12 }}
                />
                <Tooltip
                  formatter={(value, name) => [
                    `${formatFixed(Number(value), 3)} ${
                      String(name).includes('Humedad') ? '%' : 'mm'
                    }`,
                    name,
                  ]}
                  labelFormatter={(label) => `Día ${label}`}
                  contentStyle={{
                    borderRadius: '8px',
                    borderColor: '#cbd5e1',
                    boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
                  }}
                />
                <Legend verticalAlign="top" height={36} />

                {/* Rain bars */}
                <Bar
                  yAxisId="left"
                  dataKey="precipitation"
                  name="Precipitación (mm)"
                  fill="#38bdf8"
                  barSize={8}
                  radius={[4, 4, 0, 0]}
                />

                {/* Potential ET line */}
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="etPotential"
                  name="ET Potencial ETc (mm)"
                  stroke="#d97706"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                  dot={false}
                />

                {/* Actual ET area */}
                <Area
                  yAxisId="left"
                  type="monotone"
                  dataKey="etActual"
                  name="ET Real ETa (mm)"
                  stroke="var(--agri-green)"
                  fill="var(--agri-green-subtle)"
                  strokeWidth={2.5}
                />

                {/* Soil moisture line */}
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="soilMoisture"
                  name="Humedad del Suelo (%)"
                  stroke="#2563eb"
                  strokeWidth={2}
                  dot={false}
                />

                {/* Reference line for Wilting Point */}
                {soilInfo && (
                  <ReferenceLine
                    yAxisId="right"
                    y={soilInfo.wiltingPoint}
                    label={{
                      value: `Punto de Marchitez (${soilInfo.wiltingPoint}%)`,
                      fill: '#dc2626',
                      fontSize: 11,
                    }}
                    stroke="#dc2626"
                    strokeDasharray="3 3"
                  />
                )}
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
            gap: '0.75rem',
            marginTop: '1.25rem',
            paddingTop: '1rem',
            borderTop: '1px solid var(--border-light)',
          }}
        >
          {stageCards.map((stage) => {
            const critical = stage.stage.includes('Floración');
            return (
              <div
                key={`${stage.stage}-${stage.startDay}`}
                style={{
                  padding: '0.6rem 0.8rem',
                  background: critical ? '#fee2e2' : 'var(--bg-main)',
                  borderRadius: 'var(--radius-sm)',
                }}
              >
                <span
                  style={{
                    fontSize: '0.72rem',
                    color: critical ? '#991b1b' : 'var(--text-muted)',
                    fontWeight: 700,
                  }}
                >
                  DÍAS {stage.startDay} - {stage.endDay}
                </span>
                <div
                  style={{
                    fontWeight: 700,
                    fontSize: '0.82rem',
                    color: critical ? '#991b1b' : 'var(--navy)',
                  }}
                >
                  {stage.stage}
                </div>
                <div
                  style={{
                    fontSize: '0.75rem',
                    color: critical ? '#7f1d1d' : 'var(--text-secondary)',
                  }}
                >
                  Kc: {stage.kcReference}
                </div>
              </div>
            );
          })}
        </div>

        <div style={{ marginTop: '0.85rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
          {usesReferenceStages
            ? 'No hay serie temporal con etapas del motor para esta corrida; se muestran intervalos y Kc de referencia FAO-56.'
            : 'Las etapas y sus intervalos provienen de la corrida seleccionada. Los valores de Kc son referenciales porque el motor no los incluye en la serie temporal.'}
        </div>
      </Card>

      <Card
        className="mb-6"
        title="Auditoría del Balance Hídrico Diario"
        subtitle="Identidad verificada: ΔAlmacenamiento + ETa + Drenaje profundo = Precipitación"
      >
        {currentSim.waterBalanceSummary ? (
          <>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                gap: '0.75rem',
                marginBottom: '1rem',
              }}
            >
              <div style={{ padding: '0.75rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 700 }}>Precipitación total</div>
                <div style={{ fontSize: '1rem', fontWeight: 700 }}>{formatearMm(currentSim.waterBalanceSummary.precipitationTotalMm)}</div>
              </div>
              <div style={{ padding: '0.75rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 700 }}>ETa / ETc total</div>
                <div style={{ fontSize: '1rem', fontWeight: 700 }}>
                  {formatearMm(currentSim.waterBalanceSummary.etaTotalMm)} / {formatearMm(currentSim.waterBalanceSummary.etcTotalMm)}
                </div>
              </div>
              <div style={{ padding: '0.75rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 700 }}>Drenaje profundo</div>
                <div style={{ fontSize: '1rem', fontWeight: 700 }}>{formatearMm(currentSim.waterBalanceSummary.deepDrainageTotalMm)}</div>
              </div>
              <div style={{ padding: '0.75rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 700 }}>Error máximo diario</div>
                <div style={{ fontSize: '1rem', fontWeight: 700 }}>{formatearMm(currentSim.waterBalanceSummary.maxDailyBalanceErrorMm)}</div>
              </div>
              <div style={{ padding: '0.75rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 700 }}>Rebase por profundidad radicular</div>
                <div style={{ fontSize: '1rem', fontWeight: 700 }}>{formatearMm(currentSim.waterBalanceSummary.rootDepthStorageRebaseTotalMm)}</div>
              </div>
            </div>

            <div style={{ overflowX: 'auto', maxHeight: '320px', border: '1px solid var(--border-light)', borderRadius: 'var(--radius-md)' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' }}>
                <thead style={{ position: 'sticky', top: 0, background: 'var(--bg-main)' }}>
                  <tr>
                    <th style={{ padding: '0.5rem', textAlign: 'left' }}>Día</th>
                    <th style={{ padding: '0.5rem', textAlign: 'right' }}>P</th>
                    <th style={{ padding: '0.5rem', textAlign: 'right' }}>ETc</th>
                    <th style={{ padding: '0.5rem', textAlign: 'right' }}>ETa</th>
                    <th style={{ padding: '0.5rem', textAlign: 'right' }}>Drenaje</th>
                    <th style={{ padding: '0.5rem', textAlign: 'right' }}>ΔS</th>
                    <th style={{ padding: '0.5rem', textAlign: 'right' }}>Error</th>
                    <th style={{ padding: '0.5rem', textAlign: 'right' }}>Rebase radicular</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleWaterRows.map((point) => {
                    const balance = point.waterBalance;
                    if (!balance) return null;
                    return (
                      <tr key={point.day} style={{ borderTop: '1px solid var(--border-light)' }}>
                        <td style={{ padding: '0.4rem 0.5rem' }}>{point.day}</td>
                        <td style={{ padding: '0.4rem 0.5rem', textAlign: 'right' }}>{formatFixed(balance.precipitationMm, 3)}</td>
                        <td style={{ padding: '0.4rem 0.5rem', textAlign: 'right' }}>{formatFixed(balance.etcMm, 3)}</td>
                        <td style={{ padding: '0.4rem 0.5rem', textAlign: 'right' }}>{formatFixed(balance.etaMm, 3)}</td>
                        <td style={{ padding: '0.4rem 0.5rem', textAlign: 'right' }}>{formatFixed(balance.deepDrainageMm, 3)}</td>
                        <td style={{ padding: '0.4rem 0.5rem', textAlign: 'right' }}>{formatFixed(balance.storageChangeMm, 3)}</td>
                        <td style={{ padding: '0.4rem 0.5rem', textAlign: 'right' }}>{formatFixed(balance.balanceErrorMm, 3)}</td>
                        <td style={{ padding: '0.4rem 0.5rem', textAlign: 'right' }}>{formatFixed(balance.rootDepthStorageRebaseMm, 3)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div
              style={{
                marginTop: '0.65rem',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '0.75rem',
                flexWrap: 'wrap',
                fontSize: '0.78rem',
                color: 'var(--text-muted)',
              }}
            >
              <span>
                Mostrando {Math.min(waterRowsVisible, waterBalanceRows.length)} de{' '}
                {waterBalanceRows.length} registros diarios. La exportación CSV/JSON conserva el
                conjunto completo.
              </span>
              {waterBalanceRows.length > 20 && (
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() =>
                    setWaterRowsVisible((actual) =>
                      actual >= waterBalanceRows.length ? 20 : waterBalanceRows.length
                    )
                  }
                >
                  {waterRowsVisible >= waterBalanceRows.length
                    ? 'Mostrar solo 20 registros'
                    : `Mostrar los ${waterBalanceRows.length} días`}
                </button>
              )}
            </div>

            <div style={{ marginTop: '0.85rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              Escorrentía superficial: {formatearMm(currentSim.waterBalanceSummary.surfaceRunoffTotalMm)} (proceso no modelado). ΔS es la suma diaria dentro de cada volumen de control; el rebase por profundidad radicular cambia ese volumen y no es una entrada de agua ni precipitación.
            </div>
          </>
        ) : (
          <div style={{ padding: '1rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-md)', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
            No hay diagnósticos de balance hídrico disponibles para esta corrida. Los valores no se sustituyen por cero.
          </div>
        )}
      </Card>

      {/* Two Column Layout: Spatial Grid Heatmap & Agronomic Details */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(380px, 100%), 1fr))',
          gap: '1.5rem',
          marginTop: '1.5rem',
        }}
      >
        {/* Spatial Grid Heatmap of Parcel */}
        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Layers size={20} color="var(--navy)" />
              <span>Distribución Espacial del Estrés en la Parcela</span>
            </div>
          }
          subtitle={`${spatialInfo.subtitle} · ${currentSim.config.zoneName}`}
        >
          <div style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              {spatialInfo.isAggregated
                ? 'Cada cuadro visual es una agregación de celdas reales. Pase el cursor para inspeccionar el bloque:'
                : 'Pase el cursor sobre las celdas para inspeccionar el punto espacial:'}
            </span>
            <div style={{ display: 'flex', gap: '0.5rem', fontSize: '0.72rem' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
                <span style={{ width: 8, height: 8, background: '#16a34a', borderRadius: 2 }} /> Óptimo
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
                <span style={{ width: 8, height: 8, background: '#d97706', borderRadius: 2 }} /> Moderado
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
                <span style={{ width: 8, height: 8, background: '#dc2626', borderRadius: 2 }} /> Crítico
              </span>
            </div>
          </div>

          {currentSim.spatialGrid.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '2.5rem 1rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-md)' }}>
              <Layers size={32} color="var(--text-muted)" style={{ marginBottom: '0.5rem' }} />
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                {currentSim.status === 'completed'
                  ? 'No hay matriz espacial 2D registrada para esta corrida.'
                  : 'La distribución espacial del estrés se calculará al ejecutar la simulación con el motor C++.'}
              </p>
            </div>
          ) : (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: `repeat(${Math.max(spatialInfo.visualCols, 1)}, 1fr)`,
                gap: '6px',
                padding: '12px',
                background: 'var(--bg-main)',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-color)',
              }}
            >
              {currentSim.spatialGrid.map((cell, idx) => {
                const block = describeSpatialBlock(
                  cell,
                  currentSim.config.gridConfig,
                  spatialInfo
                );
                const title = block
                  ? `Bloque visual X=${cell.x}, Y=${cell.y} · CWSI=${formatFixed(
                      cell.cwsi,
                      3
                    )} · Humedad=${formatFixed(cell.moisture, 1)}% · Resume ${
                      block.cellCount
                    } celdas reales (filas ${block.rowStart + 1}-${block.rowEnd}, columnas ${
                      block.colStart + 1
                    }-${block.colEnd})`
                  : `Bloque visual X=${cell.x}, Y=${cell.y} · CWSI=${formatFixed(
                      cell.cwsi,
                      3
                    )}`;
                return (
                  <div
                    key={idx}
                    className="grid-cell"
                    title={title}
                    style={{
                      backgroundColor: getCellColor(cell.cwsi),
                      height: '42px',
                    }}
                    onMouseEnter={() => setSelectedCell(cell)}
                  >
                    {formatFixed(cell.cwsi, 2)}
                  </div>
                );
              })}
            </div>
          )}

          {/* Cell inspector box */}
          <div
            style={{
              marginTop: '1rem',
              padding: '0.85rem',
              background: 'var(--soft-green)',
              borderRadius: 'var(--radius-md)',
              fontSize: '0.84rem',
              color: 'var(--agri-green-dark)',
            }}
          >
            {selectedCell ? (
              <div>
                <strong>Bloque visual:</strong> X: {selectedCell.x}, Y: {selectedCell.y} •{' '}
                <strong>CWSI promedio:</strong> {formatFixed(selectedCell.cwsi, 3)} •{' '}
                <strong>Humedad promedio:</strong> {formatFixed(selectedCell.moisture, 1)}% •{' '}
                <strong>Riesgo:</strong> {selectedCell.riskLevel.toUpperCase()}
                {spatialBlock && (
                  <>
                    {' '}• <strong>Agregación:</strong> {spatialBlock.cellCount} celdas reales
                    (filas {spatialBlock.rowStart + 1}-{spatialBlock.rowEnd}, columnas{' '}
                    {spatialBlock.colStart + 1}-{spatialBlock.colEnd})
                  </>
                )}
              </div>
            ) : (
              <div>
                {spatialInfo.isAggregated
                  ? 'Posicione el cursor sobre un bloque agregado para ver el promedio y las celdas reales que resume.'
                  : 'Posicione el cursor sobre cualquier cuadrante para ver métricas micrometeorológicas.'}
              </div>
            )}
          </div>
        </Card>

        {/* Agronomic Technical Summary */}
        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Wheat size={20} color="var(--agri-green)" />
              <span>Diagnóstico Agronómico del Chaco</span>
            </div>
          }
          subtitle="Indicadores calculados a partir de la corrida seleccionada; sin conclusiones prefijadas"
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ padding: '0.85rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-md)' }}>
              <div style={{ fontWeight: 700, color: 'var(--navy)', fontSize: '0.9rem' }}>
                Período de mayor estrés
              </div>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: '0.3rem' }}>
                {peakStressPoint
                  ? `Día ${peakStressPoint.day} (${peakStressPoint.phenologicalStage}): CWSI ${formatFixed(peakStressPoint.cwsi, 3)}, humedad del suelo ${formatFixed(peakStressPoint.soilMoisture, 1)}%.`
                  : 'No hay serie temporal registrada para identificar el pico de estrés.'}
              </p>
            </div>

            <div style={{ padding: '0.85rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-md)' }}>
              <div style={{ fontWeight: 700, color: 'var(--navy)', fontSize: '0.9rem' }}>
                Configuración evaluada ({varietyLabel(currentSim.config.cornVariety)})
              </div>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: '0.3rem' }}>
                Suelo: {soilLabel(currentSim.config.soilType)} · Escenario:{' '}
                {scenarioLabel(currentSim.config.droughtScenario)} · Duración:{' '}
                {currentSim.config.simulationDays} días. Rendimiento estimado:{' '}
                {currentSim.estimatedYieldTnHa != null
                  ? `${formatFixed(currentSim.estimatedYieldTnHa, 2)} tn/ha`
                  : 'sin datos'}; pérdida:{' '}
                {currentSim.yieldLossPercent != null
                  ? `${formatFixed(currentSim.yieldLossPercent, 1)}%`
                  : 'sin datos'}.
              </p>
            </div>

            <div style={{ padding: '0.85rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-md)' }}>
              <div style={{ fontWeight: 700, color: 'var(--navy)', fontSize: '0.9rem' }}>
                Déficit registrado
              </div>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: '0.3rem' }}>
                {currentSim.waterDeficitMm != null
                  ? `Déficit acumulado: ${formatFixed(currentSim.waterDeficitMm, 1)} mm. Cualquier recomendación de riego requiere validación agronómica adicional.`
                  : 'No hay déficit acumulado registrado; no se emiten recomendaciones de riego.'}
              </p>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
