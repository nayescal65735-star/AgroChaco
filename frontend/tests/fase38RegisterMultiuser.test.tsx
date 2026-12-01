import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { SystemHealthStatus, User } from '../src/types';

const apiMocks = vi.hoisted(() => ({
  systemHealth: {
    backend: 'online',
    database: 'connected',
    clusterNodes: 0,
    activeJobs: 0,
  } as SystemHealthStatus,
  register: vi.fn(),
  login: vi.fn(),
  me: vi.fn(),
  list: vi.fn(),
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
    list: apiMocks.list,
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
    getFullSystemStatus: vi.fn(async () => apiMocks.systemHealth),
    checkBackendHealth: vi.fn(async () => ({ online: true })),
    checkDatabaseHealth: vi.fn(async () => ({ connected: true })),
  },
}));

import App from '../src/App';

const USER_NEW: User = {
  id: '2',
  name: 'Dra. Elena Vargas',
  email: 'elena.vargas@agrochaco.edu.bo',
  role: 'investigador',
  institution: 'AgroChaco - Acceso Autorizado',
};

describe('Fase 38F.2: Registro de usuarios, aislamiento visual y limpieza de sesión', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    window.history.pushState({}, '', '/login');
    vi.clearAllMocks();
    apiMocks.list.mockResolvedValue({ total: 0, simulations: [] });
  });

  afterEach(() => {
    cleanup();
  });

  it('navega desde login a crear cuenta, valida formulario y maneja errores del backend', async () => {
    apiMocks.register.mockRejectedValue(
      new Error('Ya existe una cuenta registrada con ese correo electrónico.')
    );

    render(<App />);

    const crearCuentaLink = await screen.findByRole('link', { name: /Crear cuenta/i });
    fireEvent.click(crearCuentaLink);

    expect(await screen.findByRole('heading', { name: 'Crear cuenta' })).toBeTruthy();

    const nameInput = screen.getByLabelText('Nombre completo');
    const emailInput = screen.getByLabelText('Correo electrónico');
    const pwdInput = screen.getByLabelText('Contraseña') as HTMLInputElement;
    const confirmInput = screen.getByLabelText('Confirmar contraseña') as HTMLInputElement;
    const submitBtn = screen.getByRole('button', { name: 'Crear cuenta' });

    // Mostrar/ocultar contraseñas
    expect(pwdInput.type).toBe('password');
    fireEvent.click(screen.getByRole('button', { name: 'Mostrar contraseña' }));
    expect(pwdInput.type).toBe('text');
    fireEvent.click(screen.getByRole('button', { name: 'Mostrar confirmación de contraseña' }));
    expect(confirmInput.type).toBe('text');

    // Validación de nombre obligatorio
    fireEvent.click(submitBtn);
    expect((await screen.findByRole('alert')).textContent).toContain('nombre completo');

    // Validación de correo
    fireEvent.change(nameInput, { target: { value: 'Dra. Elena Vargas' } });
    fireEvent.change(emailInput, { target: { value: 'correo-invalido' } });
    fireEvent.click(submitBtn);
    expect((await screen.findByRole('alert')).textContent).toContain('correo electrónico válido');

    // Validación de longitud de contraseña
    fireEvent.change(emailInput, { target: { value: 'elena.vargas@agrochaco.edu.bo' } });
    fireEvent.change(pwdInput, { target: { value: '1234567' } });
    fireEvent.click(submitBtn);
    expect((await screen.findByRole('alert')).textContent).toContain('al menos 8 caracteres');

    // Validación de coincidencia
    fireEvent.change(pwdInput, { target: { value: 'ClaveSegura2026!' } });
    fireEvent.change(confirmInput, { target: { value: 'OtraClave2026!' } });
    fireEvent.click(submitBtn);
    expect((await screen.findByRole('alert')).textContent).toContain('no coinciden');

    // Error del backend (correo duplicado)
    fireEvent.change(confirmInput, { target: { value: 'ClaveSegura2026!' } });
    fireEvent.click(submitBtn);
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Ya existe una cuenta registrada');
    });
  });

  it('registra un usuario nuevo, redirige al login, muestra dashboard vacío y limpia caché al cambiar de cuenta', async () => {
    apiMocks.register.mockResolvedValue({
      message: 'Cuenta creada correctamente. Ya puede iniciar sesión.',
      user: USER_NEW,
    });
    apiMocks.login.mockResolvedValue({
      access_token: 'jwt-usuario-nuevo',
      token_type: 'bearer',
      expires_in: 28800,
      user: USER_NEW,
    });

    // Simular que un usuario previo dejó trabajos activos en localStorage
    window.localStorage.setItem('agrochaco.activeJobs', JSON.stringify({ 'SIM-A': 'job-a' }));
    window.sessionStorage.setItem('agrochaco.activeUserEmail', 'usuario.a@agrochaco.edu.bo');

    render(<App />);

    fireEvent.click(await screen.findByRole('link', { name: /Crear cuenta/i }));

    fireEvent.change(await screen.findByLabelText('Nombre completo'), {
      target: { value: '  Dra. Elena Vargas  ' },
    });
    fireEvent.change(screen.getByLabelText('Correo electrónico'), {
      target: { value: 'ELENA.VARGAS@agrochaco.edu.bo' },
    });
    fireEvent.change(screen.getByLabelText('Contraseña'), {
      target: { value: 'ClaveSegura2026!' },
    });
    fireEvent.change(screen.getByLabelText('Confirmar contraseña'), {
      target: { value: 'ClaveSegura2026!' },
    });

    fireEvent.click(screen.getByRole('button', { name: 'Crear cuenta' }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Iniciar sesión' })).toBeTruthy();
    });
    expect(apiMocks.register).toHaveBeenCalledWith(
      'Dra. Elena Vargas',
      'elena.vargas@agrochaco.edu.bo',
      'ClaveSegura2026!'
    );
    expect(screen.getByRole('status').textContent).toContain('Cuenta creada correctamente');

    // Iniciar sesión con el usuario recién creado
    const emailInput = screen.getByLabelText('Correo electrónico') as HTMLInputElement;
    expect(emailInput.value).toBe('elena.vargas@agrochaco.edu.bo');
    fireEvent.change(screen.getByLabelText('Contraseña'), {
      target: { value: 'ClaveSegura2026!' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Iniciar sesión' }));

    await waitFor(() => {
      expect(screen.getByText(/Panel de Control & Modelado AgroChaco/i)).toBeTruthy();
    });

    // Al cambiar de cuenta se limpiaron los activeJobs del usuario anterior
    expect(window.localStorage.getItem('agrochaco.activeJobs')).toBeNull();
    expect(window.sessionStorage.getItem('agrochaco.activeUserEmail')).toBe(
      'elena.vargas@agrochaco.edu.bo'
    );

    // Estadísticas en cero y catálogos generales disponibles
    expect(screen.getByText('0 completadas • 0 en curso • 0 DEMO excluidas')).toBeTruthy();
    expect(screen.getByText('Vulnerabilidad Hídrica en el Gran Chaco')).toBeTruthy();

    // Solo los 6 módulos actuales en la navegación (sin módulo de registro)
    const nav = screen.getByRole('navigation');
    const links = Array.from(nav.querySelectorAll('a')).map((a) =>
      a.textContent?.replace(/HPC|MPI\/OMP|Activo/g, '').trim()
    );
    expect(links).toHaveLength(6);
    expect(links.some((txt) => /registro|crear cuenta/i.test(txt || ''))).toBe(false);
  });
});
