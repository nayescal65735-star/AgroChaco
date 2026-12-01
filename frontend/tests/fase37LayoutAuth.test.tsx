import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { SystemHealthStatus } from '../src/types';

const apiMocks = vi.hoisted(() => ({
  systemHealth: {
    backend: 'online',
    database: 'connected',
    clusterNodes: 3,
    activeJobs: 0,
  } as SystemHealthStatus,
  listShouldFail: false,
}));

vi.mock('../src/services/api', () => ({
  API_BASE_URL: 'http://localhost:8001',
  JOB_POLL_INTERVAL_MS: 2000,
  mensajeErrorApi: (error: unknown, fallback: string) =>
    error instanceof Error && error.message ? error.message : fallback,
  simulationService: {
    list: vi.fn(async () => {
      if (apiMocks.listShouldFail) {
        throw new Error('Backend FastAPI no disponible');
      }
      return { total: 0, simulations: [] };
    }),
    create: vi.fn(),
    getById: vi.fn(),
    delete: vi.fn(),
    execute: vi.fn(),
    getJob: vi.fn(),
    cancelJob: vi.fn(),
  },
  systemService: {
    getFullSystemStatus: vi.fn(async () => apiMocks.systemHealth),
    checkBackendHealth: vi.fn(async () => ({ online: apiMocks.systemHealth.backend === 'online' })),
    checkDatabaseHealth: vi.fn(async () => ({ connected: apiMocks.systemHealth.database === 'connected' })),
  },
}));

import App from '../src/App';

beforeEach(() => {
  window.localStorage.clear();
  window.history.pushState({}, '', '/');
  apiMocks.systemHealth = {
    backend: 'online',
    database: 'connected',
    clusterNodes: 3,
    activeJobs: 0,
  };
  apiMocks.listShouldFail = false;
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('Fase 37F-37I: Login, limpieza visual, layout y módulos', () => {
  it('protege las rutas privadas y redirige al login cuando no hay sesión', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Iniciar sesión' })).toBeTruthy();
    });

    expect(screen.getByLabelText('Correo electrónico')).toBeTruthy();
    expect(screen.queryByText(/Correo Institucional/i)).toBeNull();
    expect(screen.queryByText(/Acceso Rápido con Perfiles de Demostración/i)).toBeNull();
    expect(screen.queryByText(/localhost:8001/)).toBeNull();
    expect(screen.queryByText(/Escalabilidad Fuerte y Débil/i)).toBeNull();
  });

  it('alterna visibilidad de contraseña, valida campos y rechaza credenciales arbitrarias', async () => {
    render(<App />);

    const emailInput = await screen.findByLabelText('Correo electrónico');
    const passwordInput = screen.getByLabelText('Contraseña') as HTMLInputElement;
    const toggleBtn = screen.getByRole('button', { name: 'Mostrar contraseña' });

    expect(passwordInput.type).toBe('password');
    fireEvent.click(toggleBtn);
    expect(passwordInput.type).toBe('text');
    fireEvent.click(screen.getByRole('button', { name: 'Ocultar contraseña' }));
    expect(passwordInput.type).toBe('password');

    const submitBtn = screen.getByRole('button', { name: 'Iniciar sesión' });

    // Correo vacío o inválido
    fireEvent.click(submitBtn);
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('correo electrónico válido');

    // Contraseña vacía
    fireEvent.change(emailInput, { target: { value: 'usuario@ejemplo.bo' } });
    fireEvent.click(submitBtn);
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('contraseña');

    // Credenciales arbitrarias no deben iniciar sesión
    fireEvent.change(passwordInput, { target: { value: 'cualquierclave' } });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('/api/auth/login');
    });
    expect(window.localStorage.getItem('agrochaco_auth_user')).toBeNull();
  });

  it('permite acceso académico explícito, muestra solo los 6 módulos y permite cerrar sesión', async () => {
    render(<App />);

    const academicBtn = await screen.findByRole('button', {
      name: /Ingresar con acceso académico/i,
    });
    fireEvent.click(academicBtn);

    await waitFor(() => {
      expect(screen.getByText(/Panel de Control & Modelado AgroChaco/i)).toBeTruthy();
    });

    // Solo los 6 módulos permitidos en el menú lateral
    const nav = screen.getByRole('navigation');
    const links = Array.from(nav.querySelectorAll('a')).map((a) =>
      a.textContent?.replace(/HPC|MPI\/OMP|Activo/g, '').trim()
    );
    expect(links).toEqual([
      'Dashboard',
      'Nueva Simulación',
      'Ejecución en Vivo',
      'Resultados & Análisis',
      'Benchmark & Speedup',
      'Historial de Corridas',
    ]);
    expect(screen.queryByText(/Configuración del Sistema/i)).toBeNull();

    // Sin banner amarillo global ni etiqueta Datos Demo / Sintéticos
    expect(screen.queryByText(/Datos Demo \/ Sintéticos/i)).toBeNull();
    expect(
      screen.queryByText(/Zonas, suelos, variedades y usuarios son catálogos DEMO/i)
    ).toBeNull();

    // Indicador FastAPI conectado visible y sin alerta de error cuando está online
    await waitFor(() => {
      expect(screen.getByText('FastAPI Conectado')).toBeTruthy();
    });
    expect(screen.queryByRole('alert')).toBeNull();

    // Menú de usuario y cierre de sesión (sin enlace a Perfil & Ajustes HPC)
    const userMenuBtn = screen.getByRole('button', { name: /Sesión Académica/i });
    fireEvent.click(userMenuBtn);

    expect(screen.queryByText(/Perfil & Ajustes HPC/i)).toBeNull();
    const logoutBtn = screen.getByRole('menuitem', { name: /Cerrar sesión/i });
    fireEvent.click(logoutBtn);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Iniciar sesión' })).toBeTruthy();
    });
    expect(window.localStorage.getItem('agrochaco_auth_user')).toBeNull();
  });

  it('redirige /configuracion al Dashboard cuando el usuario está autenticado', async () => {
    window.localStorage.setItem(
      'agrochaco_auth_user',
      JSON.stringify({
        id: 'academic-defense-session',
        name: 'Sesión Académica',
        email: 'defensa.academica@agrochaco.local',
        role: 'investigador',
        institution: 'Acceso académico temporal',
      })
    );
    window.history.pushState({}, '', '/configuracion');

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Panel de Control & Modelado AgroChaco/i)).toBeTruthy();
    });
    expect(window.location.pathname).toBe('/');
  });

  it('muestra error de conexión cuando el backend FastAPI no está disponible', async () => {
    apiMocks.systemHealth = {
      backend: 'offline',
      database: 'disconnected',
      clusterNodes: 0,
      activeJobs: 0,
    };
    apiMocks.listShouldFail = true;

    window.localStorage.setItem(
      'agrochaco_auth_user',
      JSON.stringify({
        id: 'academic-defense-session',
        name: 'Sesión Académica',
        email: 'defensa.academica@agrochaco.local',
        role: 'investigador',
        institution: 'Acceso académico temporal',
      })
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('Sin conexión FastAPI')).toBeTruthy();
    });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('FastAPI');
  });
});
