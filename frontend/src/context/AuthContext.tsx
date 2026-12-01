import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import type { User } from '../types';
import { AuthContext, type LoginAttemptResult } from './authContextDef';
import { authService, mensajeErrorApi } from '../services/api';

const TOKEN_KEY = 'agrochaco_access_token';
const LEGACY_USER_KEY = 'agrochaco_auth_user';
const ACTIVE_JOBS_KEY = 'agrochaco.activeJobs';
const ACTIVE_USER_KEY = 'agrochaco.activeUserEmail';
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const sessionEpochRef = useRef(0);
  const isMountedRef = useRef(true);

  const logout = useCallback(() => {
    sessionEpochRef.current += 1;
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(ACTIVE_USER_KEY);
    localStorage.removeItem(LEGACY_USER_KEY);
    localStorage.removeItem(ACTIVE_JOBS_KEY);
    setUser(null);
    setIsLoading(false);
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    localStorage.removeItem(LEGACY_USER_KEY);
    const restoreEpoch = sessionEpochRef.current;

    const restore = async () => {
      try {
        if (sessionStorage.getItem(TOKEN_KEY)) {
          const current = await authService.me();
          if (isMountedRef.current && restoreEpoch === sessionEpochRef.current) {
            setUser(current);
          }
        }
      } catch {
        if (isMountedRef.current && restoreEpoch === sessionEpochRef.current) {
          sessionStorage.removeItem(TOKEN_KEY);
          setUser(null);
        }
      } finally {
        if (isMountedRef.current && restoreEpoch === sessionEpochRef.current) {
          setIsLoading(false);
        }
      }
    };

    const expired = () => {
      sessionEpochRef.current += 1;
      sessionStorage.removeItem(TOKEN_KEY);
      if (isMountedRef.current) {
        setUser(null);
        setIsLoading(false);
      }
    };

    window.addEventListener('agrochaco:unauthorized', expired);
    void restore();

    return () => {
      isMountedRef.current = false;
      window.removeEventListener('agrochaco:unauthorized', expired);
    };
  }, []);

  const loginWithCredentials = useCallback(async (
    email: string,
    password: string
  ): Promise<LoginAttemptResult> => {
    const trimmedEmail = email.trim();
    if (!EMAIL_REGEX.test(trimmedEmail)) {
      return { ok: false, message: 'Ingrese un correo electrónico válido.' };
    }

    if (!password.trim()) {
      return { ok: false, message: 'Ingrese su contraseña.' };
    }

    const loginEpoch = ++sessionEpochRef.current;
    try {
      const response = await authService.login(trimmedEmail, password);
      if (loginEpoch !== sessionEpochRef.current) {
        return { ok: false, message: 'La sesión fue interrumpida. Intente nuevamente.' };
      }
      const prevUser = sessionStorage.getItem(ACTIVE_USER_KEY);
      if (prevUser && prevUser !== response.user.email) {
        localStorage.removeItem(ACTIVE_JOBS_KEY);
      }
      sessionStorage.setItem(TOKEN_KEY, response.access_token);
      sessionStorage.setItem(ACTIVE_USER_KEY, response.user.email);
      setUser(response.user);
      setIsLoading(false);
      return { ok: true };
    } catch (error) {
      return {
        ok: false,
        message: mensajeErrorApi(error, 'No se pudo iniciar sesión.'),
      };
    }
  }, []);

  const registerAccount = useCallback(async (
    name: string,
    email: string,
    password: string,
    confirmPassword: string
  ): Promise<LoginAttemptResult> => {
    const trimmedName = name.trim();
    if (trimmedName.length < 2) {
      return {
        ok: false,
        message: 'Ingrese su nombre completo (al menos 2 caracteres).',
      };
    }

    const trimmedEmail = email.trim().toLowerCase();
    if (!EMAIL_REGEX.test(trimmedEmail)) {
      return { ok: false, message: 'Ingrese un correo electrónico válido.' };
    }

    if (!password.trim() || password.length < 8) {
      return {
        ok: false,
        message: 'La contraseña debe tener al menos 8 caracteres.',
      };
    }

    if (password !== confirmPassword) {
      return {
        ok: false,
        message: 'Las contraseñas ingresadas no coinciden.',
      };
    }

    try {
      const response = await authService.register(
        trimmedName,
        trimmedEmail,
        password
      );
      return {
        ok: true,
        message:
          response.message ||
          'Cuenta creada correctamente. Ya puede iniciar sesión.',
      };
    } catch (error) {
      return {
        ok: false,
        message: mensajeErrorApi(error, 'No se pudo crear la cuenta.'),
      };
    }
  }, []);

  return (
    <AuthContext.Provider value={{
      user,
      isAuthenticated: !!user,
      isLoading,
      loginWithCredentials,
      registerAccount,
      logout,
    }}>
      {children}
    </AuthContext.Provider>
  );
}
