import { cleanup, render, screen, waitFor } from '@testing-library/react';
import type { AxiosAdapter, InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  apiClient,
  authService,
  simulationService,
  systemService,
} from '../src/services/api';
import App from '../src/App';

function respuestaAxios(
  config: InternalAxiosRequestConfig,
  status: number,
  data: unknown,
  headers: Record<string, string> = {}
) {
  return {
    data,
    status,
    statusText: status === 200 ? 'OK' : 'Error',
    headers,
    config,
  };
}

describe('Fase 38F: Interceptores JWT reales, exportaciones autenticadas y concurrencia 401', () => {
  const originalAdapter = apiClient.defaults.adapter;

  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    window.history.pushState({}, '', '/');
  });

  afterEach(() => {
    cleanup();
    apiClient.defaults.adapter = originalAdapter;
    vi.restoreAllMocks();
  });

  it('envía Bearer JWT en exportaciones CSV, JSON y endpoints privados', async () => {
    const solicitudes: Array<{ url?: string; auth?: string }> = [];
    window.sessionStorage.setItem('agrochaco_access_token', 'jwt-export-123');

    const adapter: AxiosAdapter = async (config) => {
      const auth =
        typeof config.headers?.get === 'function'
          ? String(config.headers.get('Authorization') || '')
          : String((config.headers as Record<string, unknown>)?.Authorization || '');
      solicitudes.push({ url: config.url, auth });

      if (config.url?.endsWith('/export/csv')) {
        return respuestaAxios(config, 200, new Blob(['dia,cwsi\n1,0.1'], { type: 'text/csv' }), {
          'content-disposition': 'attachment; filename="SIM-1.csv"',
        });
      }
      if (config.url?.endsWith('/export/json')) {
        return respuestaAxios(config, 200, new Blob(['{"id":"SIM-1"}'], { type: 'application/json' }), {
          'content-disposition': 'attachment; filename="SIM-1.json"',
        });
      }
      if (config.url === '/api/database/test') {
        return respuestaAxios(config, 200, {
          estado: 'conectado',
          base_datos: 'agrochaco',
          version: 'PostgreSQL 16',
        });
      }
      return respuestaAxios(config, 200, {
        id: '1',
        name: 'Investigador',
        email: 'investigador@agrochaco.edu.bo',
        role: 'investigador',
        institution: 'AgroChaco',
      });
    };
    apiClient.defaults.adapter = adapter;

    const csv = await simulationService.exportCsv('SIM-1');
    const json = await simulationService.exportJson('SIM-1');
    const db = await systemService.checkDatabaseHealth();
    const me = await authService.me();

    expect(csv.filename).toBe('SIM-1.csv');
    expect(json.filename).toBe('SIM-1.json');
    expect(db.connected).toBe(true);
    expect(me.email).toBe('investigador@agrochaco.edu.bo');
    expect(solicitudes).toHaveLength(4);
    for (const req of solicitudes) {
      expect(req.auth).toBe('Bearer jwt-export-123');
    }
  });

  it('maneja respuestas 401 concurrentes una sola vez y protege sesiones nuevas contra 401 obsoletos', async () => {
    const unauthorizedEvents = vi.fn();
    window.addEventListener('agrochaco:unauthorized', unauthorizedEvents);

    try {
      // Caso 1: dos peticiones concurrentes fallan con 401 usando el mismo token T1
      window.sessionStorage.setItem('agrochaco_access_token', 'token-T1');
      apiClient.defaults.adapter = async (config) => {
        const error = Object.assign(new Error('Unauthorized'), {
          config,
          response: respuestaAxios(config, 401, { detail: 'Token expirado' }),
        });
        throw error;
      };

      const resultados = await Promise.allSettled([
        simulationService.list(),
        systemService.checkDatabaseHealth(),
      ]);

      expect(resultados[0].status).toBe('rejected');
      expect(window.sessionStorage.getItem('agrochaco_access_token')).toBeNull();
      expect(unauthorizedEvents).toHaveBeenCalledTimes(1);

      // Caso 2: respuesta 401 rezagada de T1 llega cuando ya hay un token nuevo T2
      unauthorizedEvents.mockClear();
      let liberarT1: (() => void) | null = null;
      window.sessionStorage.setItem('agrochaco_access_token', 'token-T1');

      apiClient.defaults.adapter = (config) =>
        new Promise((_, reject) => {
          liberarT1 = () => {
            reject(
              Object.assign(new Error('Stale 401'), {
                config,
                response: respuestaAxios(config, 401, { detail: 'Token expirado' }),
              })
            );
          };
        });

      const promesaT1 = simulationService.list();
      await waitFor(() => expect(liberarT1).not.toBeNull());

      // Usuario inicia nueva sesión con T2 antes de que vuelva el error de T1
      window.sessionStorage.setItem('agrochaco_access_token', 'token-T2');
      liberarT1!();

      await expect(promesaT1).rejects.toThrow();
      expect(window.sessionStorage.getItem('agrochaco_access_token')).toBe('token-T2');
      expect(unauthorizedEvents).not.toHaveBeenCalled();

      // Caso 3: 401 en /api/auth/login no dispara agrochaco:unauthorized
      apiClient.defaults.adapter = async (config) => {
        throw Object.assign(new Error('Bad credentials'), {
          config,
          response: respuestaAxios(config, 401, { detail: 'Credenciales inválidas' }),
        });
      };
      await expect(authService.login('a@b.bo', 'mal')).rejects.toThrow();
      expect(unauthorizedEvents).not.toHaveBeenCalled();
    } finally {
      window.removeEventListener('agrochaco:unauthorized', unauthorizedEvents);
    }
  });

  it('limpia token expirado si /api/auth/me devuelve 401 al recargar y no ejecuta consultas privadas', async () => {
    const urlsConsultadas: string[] = [];
    window.sessionStorage.setItem('agrochaco_access_token', 'token-expirado');

    apiClient.defaults.adapter = async (config) => {
      urlsConsultadas.push(config.url || '');
      throw Object.assign(new Error('Token expirado'), {
        config,
        response: respuestaAxios(config, 401, { detail: 'Token inválido o expirado.' }),
      });
    };

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Iniciar sesión' })).toBeTruthy();
    });
    expect(window.sessionStorage.getItem('agrochaco_access_token')).toBeNull();
    expect(urlsConsultadas).toEqual(['/api/auth/me']);
  });
});
