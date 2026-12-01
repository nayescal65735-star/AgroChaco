import {
  laboratorySummary,
  laboratoryMeasurements,
} from '../data/laboratoryBenchmark';
import { useState } from 'react';
import { useSimulations } from '../context';
import { Card } from '../components/common/Card';
import { StatCard } from '../components/common/StatCard';
import { EngineBadge } from '../components/common/EngineBadge';
import {
  EfficiencyValue,
  SpeedupValue,
} from '../components/common/PerformanceMetricValue';
import {
  Zap,
  Server,
  Layers,
  Cpu,
  TrendingUp,
  Clock,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from 'recharts';

export interface ExperimentalBenchmarkRecord {
  engine: 'secuencial' | 'openmp' | 'mpi' | 'hibrido';
  motor: string;
  label: string;
  recursos: string;
  promedioSegundos: number;
  medianaSegundos: number;
  speedup: number;
  eficienciaPorcentaje: number;
  hardware: string;
}

const EXPERIMENTAL_CPLUSPLUS_BENCHMARKS = laboratorySummary;
const EXPERIMENTAL_RAW_MEASUREMENTS = laboratoryMeasurements;

const baseline = laboratorySummary.find(
  item => item.engine === 'secuencial'
)!;

const fastest = laboratorySummary.reduce(
  (a, b) => a.medianaSegundos < b.medianaSegundos ? a : b
);

const fastestWall = laboratorySummary.reduce(
  (a, b) => a.wallMedianSeconds < b.wallMedianSeconds ? a : b
);

const bestMpi = laboratorySummary.find(
  item => item.id === 'mpi-3-1'
)!;

export function PerformanceComparison() {
  const { simulations } = useSimulations();
  const [selectedParadigm, setSelectedParadigm] = useState<'all' | 'secuencial' | 'openmp' | 'mpi' | 'hibrido'>('all');

  const matchesParadigm = (engine: ExperimentalBenchmarkRecord['engine']) =>
    selectedParadigm === 'all' || engine === selectedParadigm;

  const realCompletedSimulations = simulations.filter(
    (s) => !s.isDemo && s.status === 'completed' && s.executionTimeSeconds != null
  );

  const filteredSummary = EXPERIMENTAL_CPLUSPLUS_BENCHMARKS.filter((item) => matchesParadigm(item.engine));
  const filteredMeasurements = EXPERIMENTAL_RAW_MEASUREMENTS.filter((item) => matchesParadigm(item.engine));
  const filteredRealSimulations = realCompletedSimulations.filter(
    (s) => selectedParadigm === 'all' || s.config.engine === selectedParadigm
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Comparación de Rendimiento HPC</h1>
          <p className="page-description">
            Resultados experimentales del laboratorio respaldados por archivos y ejecuciones reales registradas en PostgreSQL, presentados por separado.
          </p>
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            className={`btn btn-sm ${selectedParadigm === 'all' ? 'btn-primary' : 'btn-outline'}`}
            onClick={() => setSelectedParadigm('all')}
          >
            Todos los Motores
          </button>
          <button
            type="button"
            className={`btn btn-sm ${selectedParadigm === 'secuencial' ? 'btn-primary' : 'btn-outline'}`}
            onClick={() => setSelectedParadigm('secuencial')}
          >
            Secuencial (T1)
          </button>
          <button
            type="button"
            className={`btn btn-sm ${selectedParadigm === 'openmp' ? 'btn-primary' : 'btn-outline'}`}
            onClick={() => setSelectedParadigm('openmp')}
          >
            OpenMP
          </button>
          <button
            type="button"
            className={`btn btn-sm ${selectedParadigm === 'mpi' ? 'btn-primary' : 'btn-outline'}`}
            onClick={() => setSelectedParadigm('mpi')}
          >
            MPI
          </button>
          <button
            type="button"
            className={`btn btn-sm ${selectedParadigm === 'hibrido' ? 'btn-primary' : 'btn-outline'}`}
            onClick={() => setSelectedParadigm('hibrido')}
          >
            Híbrido
          </button>
        </div>
      </div>

      <div className="stats-grid">
        <StatCard
          label="Mediana Línea Base (T1)"
          value={`${baseline.medianaSegundos.toFixed(6)} s`}
          subtext="Secuencial · 1 trabajador (resumen.csv)"
          icon={<Clock size={24} />}
          variant="default"
        />
        <StatCard
          label="Menor Mediana de Cómputo"
          value={`${fastest.medianaSegundos.toFixed(6)} s`}
          subtext={fastest.motor}
          icon={<Zap size={24} />}
          variant="gold"
          badge="Menor mediana registrada"
        />
        <StatCard
          label="Speedup Máximo Registrado"
          value={`${fastest.speedup.toFixed(4)}×${fastest.speedup < 1 ? ' (desaceleración)' : ''}`}
          subtext={`${fastest.motor} frente a T1`}
          icon={<TrendingUp size={24} />}
          variant="agri"
        />
        <StatCard
          label="Eficiencia MPI Registrada"
          value={`${bestMpi.eficienciaPorcentaje.toFixed(2)}%`}
          subtext="MPI · 3 procesos"
          icon={<Server size={24} />}
          variant="info"
        />
      </div>

      <div style={{ marginTop: '1.75rem', marginBottom: '1rem' }}>
        <span className="system-tag">FUENTE 1 · ARCHIVOS</span>
        <h2 style={{ margin: '0.5rem 0 0.25rem', fontSize: '1.15rem', color: 'var(--navy)' }}>
          Resultados experimentales del laboratorio
        </h2>
        <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--text-muted)' }}>
          Fuente: <code>benchmarks/evidence/laboratorio-final/resumen.csv</code>, <code>mediciones.csv</code> y los JSON de cada ejecución. Malla 300×300, 120 días. Tres nodos virtuales sobre un host físico.
        </p>
      </div>

      <Card
        className="mb-6"
        title={
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Server size={20} color="var(--navy)" />
            <span>Resumen Experimental de Motores C++17 (benchmarks/evidence/laboratorio-final/resumen.csv)</span>
          </div>
        }
        subtitle="Seis configuraciones. Speedup y eficiencia calculados con las medianas."
      >
        <div className="table-container">
          <table className="agro-table">
            <thead>
              <tr>
                <th>Modalidad</th>
                <th>Recursos / Trabajadores</th>
                <th>Promedio de cómputo</th>
                <th>Mediana de cómputo</th>
                <th>Speedup ($S_p$)</th>
                <th>Eficiencia ($E_p$)</th>
                <th>Mediana total</th>
                <th>Speedup total</th>
                <th>Eficiencia total</th>
                <th>Entorno de Prueba</th>
              </tr>
            </thead>
            <tbody>
              {filteredSummary.map((item) => (
                <tr key={item.id}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <EngineBadge engine={item.engine} />
                      <span style={{ fontWeight: 600, color: 'var(--navy)' }}>{item.label}</span>
                    </div>
                  </td>
                  <td>
                    <strong>{item.recursos}</strong>
                  </td>
                  <td>
                    <strong style={{ color: 'var(--navy)' }}>{item.promedioSegundos.toFixed(4)} s</strong>
                  </td>
                  <td>{item.medianaSegundos.toFixed(4)} s</td>
                  <td>
                    <span
                      style={{
                        fontWeight: 700,
                        color: item.speedup > 3 ? 'var(--gold-dark)' : item.speedup > 1 ? 'var(--agri-green)' : 'inherit',
                      }}
                    >
                      {item.speedup.toFixed(4)}×
                    </span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <span>{item.eficienciaPorcentaje.toFixed(2)}%</span>
                      <div
                        style={{
                          width: '45px',
                          height: '6px',
                          background: '#e2e8f0',
                          borderRadius: '3px',
                          overflow: 'hidden',
                        }}
                      >
                        <div
                          style={{
                            width: `${Math.min(100, item.eficienciaPorcentaje)}%`,
                            height: '100%',
                            background: item.eficienciaPorcentaje >= 80 ? 'var(--agri-green)' : 'var(--status-warning)',
                          }}
                        />
                      </div>
                    </div>
                  </td>
                  <td>{item.wallMedianSeconds.toFixed(6)} s</td>
                  <td>{item.wallSpeedup.toFixed(4)}×</td>
                  <td>{item.wallEfficiencyPercent.toFixed(2)}%</td>
                  <td>
                    <span className="system-tag">{item.hardware}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card
        className="mb-6"
        title={
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <TrendingUp size={20} color="var(--navy)" />
            <span>Medianas de cómputo y tiempo total</span>
          </div>
        }
        subtitle="Solo puntos experimentales disponibles; no representa una curva de escalabilidad"
      >
        <div style={{ height: '320px', width: '100%', marginTop: '0.5rem' }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={filteredSummary} margin={{ top: 15, right: 15, left: -10, bottom: 25 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="motor" tick={{ fontSize: 12 }} />
              <YAxis label={{ value: 'Tiempo (s)', angle: -90, position: 'insideLeft', fontSize: 12 }} />
              <Tooltip
                formatter={(val, name) => [`${Number(val).toFixed(4)} s`, name]}
                contentStyle={{
                  borderRadius: '8px',
                  borderColor: '#cbd5e1',
                  boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
                }}
              />
              <Legend verticalAlign="top" height={36} />
              <Bar dataKey="medianaSegundos" name="Mediana de cómputo" fill="var(--agri-green)" radius={[4, 4, 0, 0]} />
              <Bar
                dataKey="wallMedianSeconds"
                name="Mediana de tiempo total"
                fill="#64748b"
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card
        className="mb-6"
        title={
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Layers size={20} color="var(--navy)" />
            <span>Mediciones individuales (benchmarks/evidence/laboratorio-final/mediciones.csv)</span>
          </div>
        }
        subtitle="30 ejecuciones medidas: 5 repeticiones por configuración"
      >
        <div className="table-container">
          <table className="agro-table">
            <thead>
              <tr>
                <th>Modalidad</th>
                <th>Ejecución</th>
                <th>Trabajadores</th>
                <th>Tiempo medido ($T_p$)</th>
              </tr>
            </thead>
            <tbody>
              {filteredMeasurements.map((item) => (
                <tr key={item.id}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <EngineBadge engine={item.engine} />
                      <span style={{ fontWeight: 600, color: 'var(--navy)' }}>{item.motor}</span>
                    </div>
                  </td>
                  <td>{item.ejecucion}</td>
                  <td>{item.trabajadores}</td>
                  <td>
                    <strong style={{ color: 'var(--navy)' }}>{item.tiempoSegundos.toFixed(6)} s</strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(340px, 100%), 1fr))',
          gap: '1.5rem',
          marginBottom: '1.75rem',
        }}
      >
        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Cpu size={18} color="var(--agri-green)" />
              <span>Alcance de la comparación</span>
            </div>
          }
        >
          <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
            Se evaluaron seis configuraciones con una carga fija de 90.000 celdas durante 120 días. Los resultados no permiten extrapolar el rendimiento a otros equipos.
          </p>
        </Card>

        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Zap size={18} color="var(--gold-dark)" />
              <span>Observaciones sobre las medianas registradas</span>
            </div>
          }
        >
          <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
            El menor tiempo de cómputo corresponde a {fastest.motor} ({fastest.medianaSegundos.toFixed(6)} s). El menor tiempo total corresponde a {fastestWall.motor} ({fastestWall.wallMedianSeconds.toFixed(6)} s). El tiempo total incluye lanzamiento y transferencia de archivos.
          </p>
        </Card>

        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Server size={18} color="var(--engine-mpi)" />
              <span>Datos no disponibles</span>
            </div>
          }
        >
          <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
            Los archivos no incluyen desglose de comunicación, consumo de RAM ni estimaciones de GFLOPs, por lo que
            no se muestran. MPI se ejecutó sobre 3 nodos virtuales Docker alojados en un único host físico: no hay red
            inter-nodo física ni evidencia para atribuir diferencias a nodos físicos.
          </p>
        </Card>
      </div>

      <div style={{ marginTop: '1.75rem', marginBottom: '1rem' }}>
        <span className="system-tag">FUENTE 2 · POSTGRESQL</span>
        <h2 style={{ margin: '0.5rem 0 0.25rem', fontSize: '1.15rem', color: 'var(--navy)' }}>
          Ejecuciones reales registradas en PostgreSQL
        </h2>
        <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--text-muted)' }}>
          Registros completados obtenidos por FastAPI; se mantienen separados de los resultados experimentales de archivos.
        </p>
      </div>

      <Card
        className="mb-6"
        title={
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Zap size={20} color="var(--agri-green)" />
            <span>Corridas reales registradas en Base de Datos (PostgreSQL / FastAPI)</span>
          </div>
        }
        subtitle={`Simulaciones completadas con tiempo de ejecución (${realCompletedSimulations.length} registros disponibles)`}
      >
        {filteredRealSimulations.length > 0 ? (
          <div className="table-container">
            <table className="agro-table">
              <thead>
                <tr>
                  <th>ID Simulación</th>
                  <th>Nombre</th>
                  <th>Modalidad</th>
                  <th>Recursos HPC</th>
                  <th>Malla / Días</th>
                  <th>Tiempo ($T_p$)</th>
                  <th>Speedup ($S_p$)</th>
                  <th>Eficiencia ($E_p$)</th>
                  <th>Estrés CWSI</th>
                </tr>
              </thead>
              <tbody>
                {filteredRealSimulations.map((sim) => {
                  const threads = sim.config.openmpThreads || 1;
                  const procs = sim.config.mpiProcesses || 1;
                  const resourcesLabel =
                    sim.config.engine === 'secuencial'
                      ? '1 hilo (mono-núcleo)'
                      : sim.config.engine === 'openmp'
                      ? `${threads} hilos OpenMP`
                      : sim.config.engine === 'mpi'
                      ? `${procs} procesos MPI`
                      : `${procs} procs × ${threads} hilos (${procs * threads} trabajadores)`;

                  return (
                    <tr key={sim.id}>
                      <td>
                        <code style={{ fontWeight: 700 }}>{sim.id}</code>
                      </td>
                      <td>
                        <span style={{ fontWeight: 600, color: 'var(--navy)' }}>{sim.config.name}</span>
                      </td>
                      <td>
                        <EngineBadge
                          engine={sim.config.engine}
                          threads={sim.config.openmpThreads}
                          processes={sim.config.mpiProcesses}
                        />
                      </td>
                      <td>{resourcesLabel}</td>
                      <td>
                        {sim.config.gridConfig.rows}x{sim.config.gridConfig.cols} ({sim.config.simulationDays}d)
                      </td>
                      <td>
                        <strong style={{ color: 'var(--navy)' }}>
                          {sim.executionTimeSeconds != null ? `${sim.executionTimeSeconds.toFixed(4)} s` : '-'}
                        </strong>
                      </td>
                      <td>
                        <span style={{ fontWeight: 700, color: 'var(--agri-green)' }}>
                          <SpeedupValue value={sim.speedup} />
                        </span>
                      </td>
                      <td>
                        <EfficiencyValue
                          efficiency={sim.efficiency}
                          speedup={sim.speedup}
                        />
                      </td>
                      <td>{sim.averageCWSI != null ? sim.averageCWSI.toFixed(3) : '-'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', margin: 0 }}>
            {selectedParadigm === 'all'
              ? 'No hay simulaciones completadas registradas actualmente.'
              : 'No hay simulaciones completadas registradas para la modalidad seleccionada.'}
          </p>
        )}
      </Card>
    </div>
  );
}
