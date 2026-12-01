import { useState, type ReactNode } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { useSimulations } from '../../context';

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { systemHealth, connectionError, refreshSystemHealth } = useSimulations();

  const showConnectionError =
    systemHealth.backend === 'offline' || Boolean(connectionError);

  return (
    <div className="app-container">
      <Sidebar
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="main-wrapper">
        <Header onToggleSidebar={() => setSidebarOpen(!sidebarOpen)} />

        <main className="content-area">
          <div className="content-area-inner">
            {showConnectionError && (
              <div className="connection-error-alert" role="alert">
                <div className="connection-error-content">
                  <AlertCircle size={18} style={{ flexShrink: 0 }} />
                  <span>
                    {connectionError ||
                      'No hay conexión con el backend FastAPI. Verifique que la API y PostgreSQL estén activos.'}
                  </span>
                </div>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => {
                    void refreshSystemHealth();
                  }}
                >
                  <RefreshCw size={13} />
                  <span>Reintentar</span>
                </button>
              </div>
            )}
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
