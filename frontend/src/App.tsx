import type { ReactNode } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, SimulationProvider, useAuth } from './context';
import { AppLayout } from './components/layout/AppLayout';

import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { Dashboard } from './pages/Dashboard';
import { NewSimulation } from './pages/NewSimulation';
import { SimulationExecution } from './pages/SimulationExecution';
import { Results } from './pages/Results';
import { PerformanceComparison } from './pages/PerformanceComparison';
import { History } from './pages/History';

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) return <div>Verificando sesión...</div>;

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return <>{children}</>;
}

function AuthenticatedProviders({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) return <div>Verificando sesión...</div>;

  return isAuthenticated
    ? <SimulationProvider>{children}</SimulationProvider>
    : <>{children}</>;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AuthenticatedProviders>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/registro" element={<Register />} />

            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <Dashboard />
                  </AppLayout>
                </ProtectedRoute>
              }
            />

            <Route
              path="/nueva-simulacion"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <NewSimulation />
                  </AppLayout>
                </ProtectedRoute>
              }
            />

            <Route
              path="/ejecucion"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <SimulationExecution />
                  </AppLayout>
                </ProtectedRoute>
              }
            />

            <Route
              path="/resultados"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <Results />
                  </AppLayout>
                </ProtectedRoute>
              }
            />

            <Route
              path="/comparacion-rendimiento"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <PerformanceComparison />
                  </AppLayout>
                </ProtectedRoute>
              }
            />

            <Route
              path="/historial"
              element={
                <ProtectedRoute>
                  <AppLayout>
                    <History />
                  </AppLayout>
                </ProtectedRoute>
              }
            />

            <Route path="/configuracion" element={<Navigate to="/" replace />} />

            {/* Fallback route */}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AuthenticatedProviders>
      </AuthProvider>
    </BrowserRouter>
  );
}
