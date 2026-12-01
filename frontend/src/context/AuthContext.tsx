import { useState, useEffect, type ReactNode } from 'react';
import type { User } from '../types';
import { AuthContext, type LoginAttemptResult } from './authContextDef';

const AUTH_STORAGE_KEY = 'agrochaco_auth_user';
const ACADEMIC_USER_ID = 'academic-defense-session';

const ACADEMIC_ACCESS_USER: User = {
  id: ACADEMIC_USER_ID,
  name: 'Sesión Académica',
  email: 'defensa.academica@agrochaco.local',
  role: 'investigador',
  institution: 'Acceso académico temporal (sin autenticación backend)',
};

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function readStoredUser(): User | null {
  if (typeof window === 'undefined') {
    return null;
  }
  try {
    const stored = window.localStorage.getItem(AUTH_STORAGE_KEY);
    if (!stored) {
      return null;
    }
    const parsed: unknown = JSON.parse(stored);
    if (
      !parsed ||
      typeof parsed !== 'object' ||
      Array.isArray(parsed)
    ) {
      window.localStorage.removeItem(AUTH_STORAGE_KEY);
      return null;
    }
    const candidate = parsed as Partial<User>;
    // Only restore valid academic session objects; discard legacy fake demo profiles.
    if (
      candidate.id !== ACADEMIC_USER_ID ||
      typeof candidate.name !== 'string' ||
      typeof candidate.email !== 'string' ||
      typeof candidate.role !== 'string' ||
      typeof candidate.institution !== 'string'
    ) {
      window.localStorage.removeItem(AUTH_STORAGE_KEY);
      return null;
    }
    return candidate as User;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(readStoredUser);

  useEffect(() => {
    if (typeof window === 'undefined') {
      return;
    }
    if (user) {
      window.localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user));
    } else {
      window.localStorage.removeItem(AUTH_STORAGE_KEY);
    }
  }, [user]);

  const loginWithCredentials = async (
    email: string,
    password: string
  ): Promise<LoginAttemptResult> => {
    const trimmedEmail = email.trim();
    if (!trimmedEmail || !EMAIL_PATTERN.test(trimmedEmail)) {
      return {
        ok: false,
        message: 'Ingrese un correo electrónico válido.',
      };
    }
    if (!password.trim()) {
      return {
        ok: false,
        message: 'Ingrese su contraseña.',
      };
    }

    // El backend FastAPI actual no expone endpoints de autenticación ni tabla de usuarios.
    // No se aceptan credenciales arbitrarias ni contraseñas fijas en frontend.
    return {
      ok: false,
      message:
        'Autenticación con credenciales no disponible: el backend FastAPI aún no implementa registro/login de usuarios (/api/auth/login), almacenamiento con hash de contraseñas en PostgreSQL ni emisión de tokens JWT. Utilice el acceso académico temporal habilitado para evaluación.',
    };
  };

  const loginAcademicAccess = () => {
    setUser(ACADEMIC_ACCESS_USER);
  };

  const logout = () => {
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: !!user,
        isAcademicSession: user?.id === ACADEMIC_USER_ID,
        loginWithCredentials,
        loginAcademicAccess,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
