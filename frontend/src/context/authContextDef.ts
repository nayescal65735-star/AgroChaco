import { createContext } from 'react';
import type { User } from '../types';

export interface LoginAttemptResult {
  ok: boolean;
  message?: string;
}

export interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  loginWithCredentials: (email: string, password: string) => Promise<LoginAttemptResult>;
  registerAccount: (
    name: string,
    email: string,
    password: string,
    confirmPassword: string
  ) => Promise<LoginAttemptResult>;
  logout: () => void;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);
