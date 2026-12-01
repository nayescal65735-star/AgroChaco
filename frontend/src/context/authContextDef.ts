import { createContext } from 'react';
import type { User } from '../types';

export interface LoginAttemptResult {
  ok: boolean;
  message?: string;
}

export interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isAcademicSession: boolean;
  loginWithCredentials: (email: string, password: string) => Promise<LoginAttemptResult>;
  loginAcademicAccess: () => void;
  logout: () => void;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);
