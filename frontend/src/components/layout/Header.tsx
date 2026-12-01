import { useEffect, useRef, useState } from 'react';
import { Menu, Wifi, WifiOff, LogOut, RefreshCw, ChevronDown } from 'lucide-react';
import { useAuth, useSimulations } from '../../context';
import { useNavigate } from 'react-router-dom';

interface HeaderProps {
  onToggleSidebar: () => void;
}

export function Header({ onToggleSidebar }: HeaderProps) {
  const { user, isAcademicSession, logout } = useAuth();
  const { systemHealth, refreshSystemHealth } = useSimulations();
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (!isDropdownOpen) return;

    const handleOutsideClick = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsDropdownOpen(false);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setIsDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [isDropdownOpen]);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    await refreshSystemHealth();
    setTimeout(() => setIsRefreshing(false), 600);
  };

  const handleLogout = () => {
    setIsDropdownOpen(false);
    logout();
    navigate('/login', { replace: true });
  };

  const isOnline = systemHealth.backend === 'online';
  const isChecking = systemHealth.backend === 'checking';

  const statusText = isChecking
    ? 'Verificando FastAPI...'
    : isOnline
    ? 'FastAPI Conectado'
    : 'Sin conexión FastAPI';

  return (
    <header className="top-header">
      <div className="header-left">
        <button
          type="button"
          className="menu-toggle-btn"
          onClick={onToggleSidebar}
          aria-label="Abrir menú de navegación"
        >
          <Menu size={22} />
        </button>

        <div className="system-title-container">
          <h2>
            AgroChaco
            <span className="system-tag">HPC Gran Chaco</span>
          </h2>
          <div className="system-subtitle">
            Simulador Paralelo &amp; Distribuido • Estrés Hídrico en Zea Mays
          </div>
        </div>
      </div>

      <div className="header-right">
        {/* Backend & DB Health status badge */}
        <div
          className={`backend-indicator-badge ${isOnline ? 'online' : 'offline'}`}
          title={`FastAPI: ${systemHealth.backend} | PostgreSQL: ${systemHealth.database} | Nodos observados: por simulación; no telemetría global`}
        >
          {isOnline ? <Wifi size={14} /> : <WifiOff size={14} />}
          <span className="backend-status-text">{statusText}</span>
          <button
            type="button"
            onClick={handleRefresh}
            title="Verificar conexión con backend FastAPI"
            aria-label="Verificar conexión con backend FastAPI"
            style={{ display: 'inline-flex', padding: '2px', color: 'inherit' }}
          >
            <RefreshCw size={12} className={isRefreshing ? 'animate-spin' : ''} />
          </button>
        </div>

        {/* User profile with dropdown */}
        {user ? (
          <div ref={dropdownRef} style={{ position: 'relative' }}>
            <button
              type="button"
              className="user-profile-widget"
              onClick={() => setIsDropdownOpen((prev) => !prev)}
              aria-expanded={isDropdownOpen}
              aria-haspopup="menu"
            >
              <div className="user-avatar" aria-hidden="true">
                {user.name.charAt(0).toUpperCase()}
              </div>
              <div className="user-meta">
                <span className="user-name">{user.name}</span>
                <span className="user-role-badge">
                  {isAcademicSession ? 'MODO ACADÉMICO' : user.role.toUpperCase()}
                </span>
              </div>
              <ChevronDown size={14} color="var(--text-muted)" />
            </button>

            {isDropdownOpen && (
              <div
                className="profile-dropdown"
                role="menu"
                onClick={(e) => e.stopPropagation()}
              >
                <div style={{ padding: '0.6rem 0.8rem', borderBottom: '1px solid var(--border-light)' }}>
                  <div style={{ fontWeight: 700, color: 'var(--navy)', fontSize: '0.9rem' }}>{user.name}</div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{user.email}</div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--agri-green)', marginTop: '0.2rem', fontWeight: 600 }}>
                    {user.institution}
                  </div>
                </div>

                <button
                  type="button"
                  role="menuitem"
                  className="profile-dropdown-item danger"
                  onClick={handleLogout}
                >
                  <LogOut size={16} />
                  <span>Cerrar sesión</span>
                </button>
              </div>
            )}
          </div>
        ) : (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => navigate('/login')}
          >
            Iniciar sesión
          </button>
        )}
      </div>
    </header>
  );
}
