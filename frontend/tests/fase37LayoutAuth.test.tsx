import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { SystemHealthStatus, User } from '../src/types';

const TEST_USER: User = {
  id: '1',
  name: 'Investigador AgroChaco',
  email: 'investigador@agrochaco.edu.bo',
  role: 'investigador',
  institution: 'AgroChaco - Acceso Autorizado',
};

const apiMocks = vi.hoisted(() => ({
  systemHealth: {
    backend: 'online',
    database: 'connected',
    clusterNodes: 3,
    activeJobs: 0,
  } as SystemHealthStatus,
  listShouldFail: false,
  login: vi.fn(),
  register: vi.fn(),
  me: vi.fn(),
  list: vi.fn(),
  getFullSystemStatus: vi.fn(),
}));

vi.mock('../src/services/api', () => ({
  API_BASE_URL: 'http://localhost:8001',
  JOB_POLL_INTERVAL_MS: 2000,
  mensajeErrorApi: (error: unknown, fallback: string) =>
    error instanceof Error && error.message ? error.message : fallback,
  authService: {
    register: apiMocks.register,
    login: apiMocks.login,
    me: apiMocks.me,
  },
  simulationService: {
    list: apiMocks.list.mockImplementation(async () => {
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
    exportJson: vi.fn(),
    exportCsv: vi.fn(),
  },
  systemService: {
    getFullSystemStatus: apiMocks.getFullSystemStatus.mockImplementation(
      async () => apiMocks.systemHealth
    ),
    checkBackendHealth: vi.fn(async () => ({ online: apiMocks.systemHealth.backend === 'online' })),
    checkDatabaseHealth: vi.fn(async () => ({ connected: apiMocks.systemHealth.database === 'connected' })),
  },
}));

import App from '../src/App';

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
  window.history.pushState({}, '', '/');
  apiMocks.systemHealth = {
    backend: 'online',
    database: 'connected',
    clusterNodes: 3,
    activeJobs: 0,
  };
  apiMocks.listShouldFail = false;
  apiMocks.login.mockReset();
  apiMocks.me.mockReset();
  apiMocks.list.mockClear();
  apiMocks.getFullSystemStatus.mockClear();
  apiMocks.me.mockResolvedValue(TEST_USER);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('Fase 37F-37I y 38F: Login real JWT, limpieza visual, layout y módulos', () => {
  it('protege las rutas privadas, elimina el acceso académico temporal y no consulta datos privados sin sesión', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Iniciar sesión' })).toBeTruthy();
    });

    expect(screen.getByLabelText('Correo electrónico')).toBeTruthy();
    expect(screen.queryByText(/Acceso académico temporal/i)).toBeNull();
    expect(screen.queryByRole('button', { name: /Ingresar con acceso académico/i })).toBeNull();
    expect(screen.queryByText(/Correo Institucional/i)).toBeNull();
    expect(screen.queryByText(/Acceso Rápido con Perfiles de Demostración/i)).toBeNull();
    expect(screen.queryByText(/localhost:8001/)).toBeNull();
    expect(screen.queryByText(/Escalabilidad Fuerte y Débil/i)).toBeNull();
    expect(apiMocks.me).not.toHaveBeenCalled();
    expect(apiMocks.list).not.toHaveBeenCalled();
    expect(apiMocks.getFullSystemStatus).not.toHaveBeenCalled();
  });

  it('alterna visibilidad de contraseña, valida campos y rechaza credenciales inválidas', async () => {
    apiMocks.login.mockRejectedValue(new Error('Correo electrónico o contraseña incorrectos.'));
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

    // Credenciales rechazadas por el backend
    fireEvent.change(passwordInput, { target: { value: 'cualquierclave' } });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain(
        'Correo electrónico o contraseña incorrectos.'
      );
    });
    expect(apiMocks.login).toHaveBeenCalledWith('usuario@ejemplo.bo', 'cualquierclave');
    expect(window.sessionStorage.getItem('agrochaco_access_token')).toBeNull();
    expect(window.localStorage.getItem('agrochaco_auth_user')).toBeNull();
  });

  it('inicia sesión con credenciales válidas, muestra solo los 6 módulos y limpia la sesión al cerrar sesión', async () => {
    apiMocks.login.mockResolvedValue({
      access_token: 'jwt-token-valido',
      token_type: 'bearer',
      expires_in: 28800,
      user: TEST_USER,
    });

    render(<App />);

    const emailInput = await screen.findByLabelText('Correo electrónico');
    const passwordInput = screen.getByLabelText('Contraseña');
    const submitBtn = screen.getByRole('button', { name: 'Iniciar sesión' });

    fireEvent.change(emailInput, { target: { value: TEST_USER.email } });
    fireEvent.change(passwordInput, { target: { value: 'ClaveSegura2026!' } });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByText(/Panel de Control & Modelado AgroChaco/i)).toBeTruthy();
    });
    expect(window.sessionStorage.getItem('agrochaco_access_token')).toBe('jwt-token-valido');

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

    // Guardar estado privado simulado en localStorage para verificar limpieza en logout
    window.localStorage.setItem('agrochaco.activeJobs', JSON.stringify({ 'SIM-1': 'job-1' }));

    // Menú de usuario y cierre de sesión (sin enlace a Perfil & Ajustes HPC)
    const userMenuBtn = screen.getByRole('button', { name: /Investigador AgroChaco/i });
    fireEvent.click(userMenuBtn);

    expect(screen.queryByText(/Perfil & Ajustes HPC/i)).toBeNull();
    const logoutBtn = screen.getByRole('menuitem', { name: /Cerrar sesión/i });
    fireEvent.click(logoutBtn);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Iniciar sesión' })).toBeTruthy();
    });
    expect(window.sessionStorage.getItem('agrochaco_access_token')).toBeNull();
    expect(window.localStorage.getItem('agrochaco_auth_user')).toBeNull();
    expect(window.localStorage.getItem('agrochaco.activeJobs')).toBeNull();
  });

  it('restaura la sesión mediante /api/auth/me y redirige /configuracion al Dashboard', async () => {
    window.sessionStorage.setItem('agrochaco_access_token', 'jwt-token-recargado');
    window.history.pushState({}, '', '/configuracion');

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Panel de Control & Modelado AgroChaco/i)).toBeTruthy();
    });
    expect(apiMocks.me).toHaveBeenCalledTimes(1);
    expect(window.location.pathname).toBe('/');
  });

  it('muestra error de conexión cuando el backend FastAPI no está disponible tras restaurar sesión', async () => {
    apiMocks.systemHealth = {
      backend: 'offline',
      database: 'disconnected',
      clusterNodes: 0,
      activeJobs: 0,
    };
    apiMocks.listShouldFail = true;
    window.sessionStorage.setItem('agrochaco_access_token', 'jwt-token-valido');

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('Sin conexión FastAPI')).toBeTruthy();
    });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('FastAPI');
  });
});
