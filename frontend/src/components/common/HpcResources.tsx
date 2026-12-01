import { Cpu, Eye, Network, Server } from 'lucide-react';
import type { ExecutionEnvironment } from '../../types';
import { summarizeExecutionEnvironment } from '../../utils/executionPresentation';
import { Card } from './Card';

interface HpcResourcesProps {
  environment?: ExecutionEnvironment | null;
  executionResources?: { processes: number; threads: number; nodes: number };
  className?: string;
}

function ResourceItem({
  label,
  value,
  icon,
}: {
  label: string;
  value: string;
  icon: React.ReactNode;
}) {
  return (
    <div style={{ padding: '0.75rem', background: 'var(--bg-main)', borderRadius: 'var(--radius-md)' }}>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '0.35rem',
          fontSize: '0.72rem',
          color: 'var(--text-muted)',
          textTransform: 'uppercase',
          fontWeight: 700,
        }}
      >
        {icon}
        <span>{label}</span>
      </div>
      <div style={{ fontSize: '0.86rem', fontWeight: 600, color: 'var(--navy)', marginTop: '0.25rem' }}>
        {value}
      </div>
    </div>
  );
}

export function HpcResources({
  environment,
  executionResources,
  className = 'mb-6',
}: HpcResourcesProps) {
  const summary = summarizeExecutionEnvironment(environment);

  return (
    <Card
      className={className}
      title={
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Server size={20} color="var(--navy)" />
          <span>Trazabilidad de recursos HPC</span>
        </div>
      }
      subtitle="Recursos solicitados, planificados, efectivos y nodos observados por el motor. Los nodos observados pertenecen a esta corrida, no a la telemetría de infraestructura."
    >
      {environment ? (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
            gap: '0.75rem',
          }}
        >
          <ResourceItem
            label="Tipo de ejecución"
            value={summary.modeLabel}
            icon={<Network size={13} />}
          />
          <ResourceItem
            label="Recursos solicitados"
            value={summary.requestedLabel}
            icon={<Cpu size={13} />}
          />
          <ResourceItem
            label="Recursos planificados"
            value={summary.plannedLabel ?? 'No reportados'}
            icon={<Server size={13} />}
          />
          <ResourceItem
            label="Recursos efectivos reportados"
            value={summary.effectiveLabel}
            icon={<Cpu size={13} />}
          />
          <ResourceItem
            label="Nodos observados por el motor"
            value={summary.observedLabel}
            icon={<Eye size={13} />}
          />
          {summary.localIdentityLabel && (
            <ResourceItem
              label="Identidad local verificable"
              value={summary.localIdentityLabel}
              icon={<Server size={13} />}
            />
          )}
        </div>
      ) : (
        <div
          style={{
            padding: '0.9rem 1rem',
            background: 'var(--bg-main)',
            borderRadius: 'var(--radius-md)',
            color: 'var(--text-secondary)',
            fontSize: '0.85rem',
          }}
        >
          Esta corrida no reportó un entorno de ejecución detallado. No se infieren nodos ni se
          usan datos de infraestructura para completar la información.
          {executionResources
            ? ` Recursos persistidos en PostgreSQL: ${executionResources.processes} proceso(s), ${executionResources.threads} hilo(s), ${executionResources.nodes} nodo(s) registrados.`
            : ''}
        </div>
      )}
    </Card>
  );
}
