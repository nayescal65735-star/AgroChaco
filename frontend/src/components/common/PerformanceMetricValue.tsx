import {
  PERFORMANCE_UNAVAILABLE_MESSAGE,
  formatEfficiency,
  formatSpeedup,
  formatSpeedupCompact,
} from '../../utils/performanceMetrics';

interface SpeedupValueProps {
  value?: number | null;
  compact?: boolean;
}

export function SpeedupValue({ value, compact = false }: SpeedupValueProps) {
  if (value === null) {
    return (
      <span title="No disponible: falta una medición secuencial comparable">
        N/D
      </span>
    );
  }
  if (value === undefined) {
    return <span title="Pendiente de ejecución">Pendiente</span>;
  }
  return <>{compact ? formatSpeedupCompact(value) : formatSpeedup(value)}</>;
}

interface EfficiencyValueProps {
  efficiency?: number | null;
  speedup?: number | null;
}

export function EfficiencyValue({
  efficiency,
  speedup,
}: EfficiencyValueProps) {
  if (efficiency === undefined || speedup === undefined) {
    return <span title="Pendiente de ejecución">Pendiente</span>;
  }
  if (efficiency === null || speedup === null) {
    return (
      <span title={PERFORMANCE_UNAVAILABLE_MESSAGE}>
        N/D
      </span>
    );
  }
  return <>{formatEfficiency(efficiency, speedup)}</>;
}
