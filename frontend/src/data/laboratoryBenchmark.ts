// Generado desde benchmarks/evidence/laboratorio-final.
// No editar manualmente.

export const laboratorySummary = [
  {
    "id": "secuencial-1-1",
    "engine": "secuencial",
    "motor": "Secuencial 1P×1T",
    "label": "Secuencial 1P×1T",
    "recursos": "1 trabajadores",
    "promedioSegundos": 0.116782,
    "medianaSegundos": 0.115506,
    "speedup": 1.0,
    "eficienciaPorcentaje": 100.0,
    "wallMedianSeconds": 0.290255,
    "wallSpeedup": 1.0,
    "wallEfficiencyPercent": 100.0,
    "hardware": "Clúster Docker · 1 host físico"
  },
  {
    "id": "openmp-1-2",
    "engine": "openmp",
    "motor": "OpenMP 1P×2T",
    "label": "OpenMP 1P×2T",
    "recursos": "2 trabajadores",
    "promedioSegundos": 0.0568722,
    "medianaSegundos": 0.057365,
    "speedup": 2.013521,
    "eficienciaPorcentaje": 100.676064,
    "wallMedianSeconds": 0.224471,
    "wallSpeedup": 1.293064,
    "wallEfficiencyPercent": 64.653186,
    "hardware": "Clúster Docker · 1 host físico"
  },
  {
    "id": "mpi-2-1",
    "engine": "mpi",
    "motor": "MPI 2P×1T",
    "label": "MPI 2P×1T",
    "recursos": "2 trabajadores",
    "promedioSegundos": 0.0576684,
    "medianaSegundos": 0.057746,
    "speedup": 2.000263,
    "eficienciaPorcentaje": 100.01313,
    "wallMedianSeconds": 0.870428,
    "wallSpeedup": 0.333462,
    "wallEfficiencyPercent": 16.673101,
    "hardware": "Clúster Docker · 1 host físico"
  },
  {
    "id": "mpi-3-1",
    "engine": "mpi",
    "motor": "MPI 3P×1T",
    "label": "MPI 3P×1T",
    "recursos": "3 trabajadores",
    "promedioSegundos": 0.0399844,
    "medianaSegundos": 0.040005,
    "speedup": 2.887284,
    "eficienciaPorcentaje": 96.242796,
    "wallMedianSeconds": 0.848307,
    "wallSpeedup": 0.342158,
    "wallEfficiencyPercent": 11.405257,
    "hardware": "Clúster Docker · 1 host físico"
  },
  {
    "id": "hibrido-2-2",
    "engine": "hibrido",
    "motor": "Híbrido 2P×2T",
    "label": "Híbrido 2P×2T",
    "recursos": "4 trabajadores",
    "promedioSegundos": 0.0385678,
    "medianaSegundos": 0.039458,
    "speedup": 2.927342,
    "eficienciaPorcentaje": 73.183543,
    "wallMedianSeconds": 0.827596,
    "wallSpeedup": 0.35072,
    "wallEfficiencyPercent": 8.768006,
    "hardware": "Clúster Docker · 1 host físico"
  },
  {
    "id": "hibrido-3-2",
    "engine": "hibrido",
    "motor": "Híbrido 3P×2T",
    "label": "Híbrido 3P×2T",
    "recursos": "6 trabajadores",
    "promedioSegundos": 0.0401744,
    "medianaSegundos": 0.042004,
    "speedup": 2.749915,
    "eficienciaPorcentaje": 45.831924,
    "wallMedianSeconds": 0.845378,
    "wallSpeedup": 0.343343,
    "wallEfficiencyPercent": 5.722388,
    "hardware": "Clúster Docker · 1 host físico"
  }
] as const;

export const laboratoryMeasurements = [
  {
    "id": "strong_laboratorio_secuencial_p1_t1_measured01",
    "engine": "secuencial",
    "motor": "Secuencial 1P×1T",
    "ejecucion": 1,
    "trabajadores": 1,
    "tiempoSegundos": 0.115506,
    "wallTimeSeconds": 0.304108
  },
  {
    "id": "strong_laboratorio_secuencial_p1_t1_measured02",
    "engine": "secuencial",
    "motor": "Secuencial 1P×1T",
    "ejecucion": 2,
    "trabajadores": 1,
    "tiempoSegundos": 0.122751,
    "wallTimeSeconds": 0.280875
  },
  {
    "id": "strong_laboratorio_secuencial_p1_t1_measured03",
    "engine": "secuencial",
    "motor": "Secuencial 1P×1T",
    "ejecucion": 3,
    "trabajadores": 1,
    "tiempoSegundos": 0.118993,
    "wallTimeSeconds": 0.290255
  },
  {
    "id": "strong_laboratorio_secuencial_p1_t1_measured04",
    "engine": "secuencial",
    "motor": "Secuencial 1P×1T",
    "ejecucion": 4,
    "trabajadores": 1,
    "tiempoSegundos": 0.113515,
    "wallTimeSeconds": 0.280397
  },
  {
    "id": "strong_laboratorio_secuencial_p1_t1_measured05",
    "engine": "secuencial",
    "motor": "Secuencial 1P×1T",
    "ejecucion": 5,
    "trabajadores": 1,
    "tiempoSegundos": 0.113145,
    "wallTimeSeconds": 0.293448
  },
  {
    "id": "strong_laboratorio_openmp_p1_t2_measured01",
    "engine": "openmp",
    "motor": "OpenMP 1P×2T",
    "ejecucion": 1,
    "trabajadores": 2,
    "tiempoSegundos": 0.054916,
    "wallTimeSeconds": 0.223889
  },
  {
    "id": "strong_laboratorio_openmp_p1_t2_measured02",
    "engine": "openmp",
    "motor": "OpenMP 1P×2T",
    "ejecucion": 2,
    "trabajadores": 2,
    "tiempoSegundos": 0.055403,
    "wallTimeSeconds": 0.226189
  },
  {
    "id": "strong_laboratorio_openmp_p1_t2_measured03",
    "engine": "openmp",
    "motor": "OpenMP 1P×2T",
    "ejecucion": 3,
    "trabajadores": 2,
    "tiempoSegundos": 0.058629,
    "wallTimeSeconds": 0.224025
  },
  {
    "id": "strong_laboratorio_openmp_p1_t2_measured04",
    "engine": "openmp",
    "motor": "OpenMP 1P×2T",
    "ejecucion": 4,
    "trabajadores": 2,
    "tiempoSegundos": 0.057365,
    "wallTimeSeconds": 0.230681
  },
  {
    "id": "strong_laboratorio_openmp_p1_t2_measured05",
    "engine": "openmp",
    "motor": "OpenMP 1P×2T",
    "ejecucion": 5,
    "trabajadores": 2,
    "tiempoSegundos": 0.058048,
    "wallTimeSeconds": 0.224471
  },
  {
    "id": "strong_laboratorio_mpi_p2_t1_measured01",
    "engine": "mpi",
    "motor": "MPI 2P×1T",
    "ejecucion": 1,
    "trabajadores": 2,
    "tiempoSegundos": 0.059198,
    "wallTimeSeconds": 0.874282
  },
  {
    "id": "strong_laboratorio_mpi_p2_t1_measured02",
    "engine": "mpi",
    "motor": "MPI 2P×1T",
    "ejecucion": 2,
    "trabajadores": 2,
    "tiempoSegundos": 0.057746,
    "wallTimeSeconds": 0.870428
  },
  {
    "id": "strong_laboratorio_mpi_p2_t1_measured03",
    "engine": "mpi",
    "motor": "MPI 2P×1T",
    "ejecucion": 3,
    "trabajadores": 2,
    "tiempoSegundos": 0.057196,
    "wallTimeSeconds": 0.887695
  },
  {
    "id": "strong_laboratorio_mpi_p2_t1_measured04",
    "engine": "mpi",
    "motor": "MPI 2P×1T",
    "ejecucion": 4,
    "trabajadores": 2,
    "tiempoSegundos": 0.057958,
    "wallTimeSeconds": 0.852634
  },
  {
    "id": "strong_laboratorio_mpi_p2_t1_measured05",
    "engine": "mpi",
    "motor": "MPI 2P×1T",
    "ejecucion": 5,
    "trabajadores": 2,
    "tiempoSegundos": 0.056244,
    "wallTimeSeconds": 0.868297
  },
  {
    "id": "strong_laboratorio_mpi_p3_t1_measured01",
    "engine": "mpi",
    "motor": "MPI 3P×1T",
    "ejecucion": 1,
    "trabajadores": 3,
    "tiempoSegundos": 0.039807,
    "wallTimeSeconds": 0.753242
  },
  {
    "id": "strong_laboratorio_mpi_p3_t1_measured02",
    "engine": "mpi",
    "motor": "MPI 3P×1T",
    "ejecucion": 2,
    "trabajadores": 3,
    "tiempoSegundos": 0.040193,
    "wallTimeSeconds": 0.848307
  },
  {
    "id": "strong_laboratorio_mpi_p3_t1_measured03",
    "engine": "mpi",
    "motor": "MPI 3P×1T",
    "ejecucion": 3,
    "trabajadores": 3,
    "tiempoSegundos": 0.039841,
    "wallTimeSeconds": 0.863315
  },
  {
    "id": "strong_laboratorio_mpi_p3_t1_measured04",
    "engine": "mpi",
    "motor": "MPI 3P×1T",
    "ejecucion": 4,
    "trabajadores": 3,
    "tiempoSegundos": 0.040005,
    "wallTimeSeconds": 0.856357
  },
  {
    "id": "strong_laboratorio_mpi_p3_t1_measured05",
    "engine": "mpi",
    "motor": "MPI 3P×1T",
    "ejecucion": 5,
    "trabajadores": 3,
    "tiempoSegundos": 0.040076,
    "wallTimeSeconds": 0.841613
  },
  {
    "id": "strong_laboratorio_hibrido_p2_t2_measured01",
    "engine": "hibrido",
    "motor": "Híbrido 2P×2T",
    "ejecucion": 1,
    "trabajadores": 4,
    "tiempoSegundos": 0.041294,
    "wallTimeSeconds": 0.77412
  },
  {
    "id": "strong_laboratorio_hibrido_p2_t2_measured02",
    "engine": "hibrido",
    "motor": "Híbrido 2P×2T",
    "ejecucion": 2,
    "trabajadores": 4,
    "tiempoSegundos": 0.03809,
    "wallTimeSeconds": 0.827596
  },
  {
    "id": "strong_laboratorio_hibrido_p2_t2_measured03",
    "engine": "hibrido",
    "motor": "Híbrido 2P×2T",
    "ejecucion": 3,
    "trabajadores": 4,
    "tiempoSegundos": 0.029888,
    "wallTimeSeconds": 0.804218
  },
  {
    "id": "strong_laboratorio_hibrido_p2_t2_measured04",
    "engine": "hibrido",
    "motor": "Híbrido 2P×2T",
    "ejecucion": 4,
    "trabajadores": 4,
    "tiempoSegundos": 0.039458,
    "wallTimeSeconds": 0.83706
  },
  {
    "id": "strong_laboratorio_hibrido_p2_t2_measured05",
    "engine": "hibrido",
    "motor": "Híbrido 2P×2T",
    "ejecucion": 5,
    "trabajadores": 4,
    "tiempoSegundos": 0.044109,
    "wallTimeSeconds": 0.843577
  },
  {
    "id": "strong_laboratorio_hibrido_p3_t2_measured01",
    "engine": "hibrido",
    "motor": "Híbrido 3P×2T",
    "ejecucion": 1,
    "trabajadores": 6,
    "tiempoSegundos": 0.035509,
    "wallTimeSeconds": 0.773674
  },
  {
    "id": "strong_laboratorio_hibrido_p3_t2_measured02",
    "engine": "hibrido",
    "motor": "Híbrido 3P×2T",
    "ejecucion": 2,
    "trabajadores": 6,
    "tiempoSegundos": 0.042747,
    "wallTimeSeconds": 0.845378
  },
  {
    "id": "strong_laboratorio_hibrido_p3_t2_measured03",
    "engine": "hibrido",
    "motor": "Híbrido 3P×2T",
    "ejecucion": 3,
    "trabajadores": 6,
    "tiempoSegundos": 0.042004,
    "wallTimeSeconds": 0.84954
  },
  {
    "id": "strong_laboratorio_hibrido_p3_t2_measured04",
    "engine": "hibrido",
    "motor": "Híbrido 3P×2T",
    "ejecucion": 4,
    "trabajadores": 6,
    "tiempoSegundos": 0.045344,
    "wallTimeSeconds": 0.868102
  },
  {
    "id": "strong_laboratorio_hibrido_p3_t2_measured05",
    "engine": "hibrido",
    "motor": "Híbrido 3P×2T",
    "ejecucion": 5,
    "trabajadores": 6,
    "tiempoSegundos": 0.035268,
    "wallTimeSeconds": 0.830035
  }
] as const;
