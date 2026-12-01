import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../context';
import {
  Sprout,
  Server,
  ShieldCheck,
  BookOpen,
  AlertCircle,
  Eye,
  EyeOff,
  Loader2,
  ArrowLeft,
} from 'lucide-react';

export function Register() {
  const { isAuthenticated, registerAccount } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (isAuthenticated) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmitting) return;

    setIsSubmitting(true);
    setError('');

    try {
      const result = await registerAccount(name, email, password, confirmPassword);
      if (result.ok) {
        navigate('/login', {
          replace: true,
          state: {
            registeredEmail: email.trim().toLowerCase(),
            registrationMessage:
              result.message ||
              'Cuenta creada correctamente. Ya puede iniciar sesión.',
          },
        });
      } else {
        setError(result.message || 'No se pudo completar el registro.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      style={{
        minHeight: '100dvh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: 'linear-gradient(135deg, #17324D 0%, #0d1e30 60%, #152720 100%)',
        padding: '1.5rem',
      }}
    >
      <div
        style={{
          width: '100%',
          maxWidth: '900px',
          background: '#ffffff',
          borderRadius: 'var(--radius-xl)',
          boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.45)',
          overflow: 'hidden',
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(320px, 100%), 1fr))',
        }}
      >
        {/* Left Side: Scientific & Academic Branding */}
        <div
          style={{
            background: 'linear-gradient(160deg, #17324D 0%, #2F6B4F 100%)',
            color: '#ffffff',
            padding: '2.75rem 2.25rem',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            gap: '2rem',
          }}
        >
          <div>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.65rem',
                padding: '0.4rem 0.85rem',
                background: 'rgba(255, 255, 255, 0.12)',
                borderRadius: '9999px',
                fontSize: '0.75rem',
                fontWeight: 700,
                color: 'var(--gold)',
                letterSpacing: '0.05em',
                marginBottom: '1.5rem',
              }}
            >
              <Server size={14} />
              COMPUTACIÓN PARALELA &amp; DISTRIBUIDA
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem', marginBottom: '1rem' }}>
              <div
                style={{
                  width: '52px',
                  height: '52px',
                  borderRadius: 'var(--radius-md)',
                  background: 'var(--gold)',
                  color: 'var(--navy-dark)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                  boxShadow: '0 4px 14px rgba(215, 168, 75, 0.4)',
                }}
              >
                <Sprout size={32} />
              </div>
              <div>
                <h1 style={{ fontSize: '1.85rem', color: '#ffffff', lineHeight: 1.1 }}>AgroChaco</h1>
                <p style={{ color: '#c3d5e5', fontSize: '0.82rem', fontWeight: 500 }}>
                  Gran Chaco Boliviano (Tarija • Santa Cruz • Chuquisaca)
                </p>
              </div>
            </div>

            <p style={{ fontSize: '0.92rem', color: '#d8e5f1', lineHeight: 1.6, marginTop: '1.35rem' }}>
              Cree su cuenta de investigador para gestionar simulaciones privadas de estrés hídrico en cultivos de
              maíz (<em>Zea mays L.</em>), consultar su historial aislado y exportar sus resultados científicos.
            </p>

            <div style={{ marginTop: '1.85rem', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.82rem', color: '#e2edf7' }}>
                <ShieldCheck size={16} color="var(--gold)" />
                <span>Espacio de simulaciones privado por usuario</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.82rem', color: '#e2edf7' }}>
                <Server size={16} color="#34d399" />
                <span>Ejecución paralela OpenMP, MPI e híbrida</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', fontSize: '0.82rem', color: '#e2edf7' }}>
                <BookOpen size={16} color="#93c5fd" />
                <span>Catálogos agronómicos y benchmarks de referencia</span>
              </div>
            </div>
          </div>

          <div
            style={{
              paddingTop: '1.5rem',
              borderTop: '1px solid rgba(255, 255, 255, 0.15)',
              fontSize: '0.74rem',
              color: '#9cb5cb',
            }}
          >
            Proyecto de Investigación Aplicada • AgroChaco v1.0.0
          </div>
        </div>

        {/* Right Side: Registration Form */}
        <div
          style={{
            padding: '2.5rem 2.25rem',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            gap: '1.25rem',
          }}
        >
          <div>
            <h2 style={{ fontSize: '1.45rem', color: 'var(--navy)' }}>Crear cuenta</h2>
            <p style={{ fontSize: '0.86rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
              Complete sus datos para registrar una cuenta nueva en AgroChaco.
            </p>
          </div>

          {error && (
            <div
              role="alert"
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: '0.6rem',
                padding: '0.75rem 0.9rem',
                borderRadius: 'var(--radius-md)',
                background: '#fef2f2',
                border: '1px solid #fecaca',
                color: 'var(--status-danger)',
                fontSize: '0.82rem',
                lineHeight: 1.45,
              }}
            >
              <AlertCircle size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate>
            <div className="form-group">
              <label className="form-label" htmlFor="register-name">
                Nombre completo
              </label>
              <input
                id="register-name"
                type="text"
                autoComplete="name"
                className="form-input"
                placeholder="Ej. Dra. Elena Vargas"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  if (error) setError('');
                }}
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="register-email">
                Correo electrónico
              </label>
              <input
                id="register-email"
                type="email"
                autoComplete="email"
                className="form-input"
                placeholder="nombre@dominio.edu.bo"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (error) setError('');
                }}
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="register-password">
                Contraseña
              </label>
              <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
                <input
                  id="register-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  className="form-input"
                  style={{ paddingRight: '2.75rem' }}
                  placeholder="Mínimo 8 caracteres"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (error) setError('');
                  }}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  title={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  style={{
                    position: 'absolute',
                    right: '0.65rem',
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    padding: '0.25rem',
                    color: 'var(--text-muted)',
                    borderRadius: 'var(--radius-sm)',
                  }}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="register-confirm-password">
                Confirmar contraseña
              </label>
              <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
                <input
                  id="register-confirm-password"
                  type={showConfirmPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  className="form-input"
                  style={{ paddingRight: '2.75rem' }}
                  placeholder="Repita su contraseña"
                  value={confirmPassword}
                  onChange={(e) => {
                    setConfirmPassword(e.target.value);
                    if (error) setError('');
                  }}
                />
                <button
                  type="button"
                  onClick={() => setShowConfirmPassword((prev) => !prev)}
                  aria-label={
                    showConfirmPassword
                      ? 'Ocultar confirmación de contraseña'
                      : 'Mostrar confirmación de contraseña'
                  }
                  title={
                    showConfirmPassword
                      ? 'Ocultar confirmación de contraseña'
                      : 'Mostrar confirmación de contraseña'
                  }
                  style={{
                    position: 'absolute',
                    right: '0.65rem',
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    padding: '0.25rem',
                    color: 'var(--text-muted)',
                    borderRadius: 'var(--radius-sm)',
                  }}
                >
                  {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={isSubmitting}
              style={{ width: '100%', marginTop: '0.25rem' }}
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={16} className="animate-spin" />
                  <span>Creando cuenta...</span>
                </>
              ) : (
                <span>Crear cuenta</span>
              )}
            </button>
          </form>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '0.75rem',
              paddingTop: '0.85rem',
              borderTop: '1px solid var(--border-light)',
              fontSize: '0.84rem',
              color: 'var(--text-secondary)',
            }}
          >
            <span>¿Ya tiene una cuenta?</span>
            <Link
              to="/login"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.4rem',
                fontWeight: 700,
                color: 'var(--navy)',
                textDecoration: 'none',
              }}
            >
              <ArrowLeft size={15} />
              <span>Iniciar sesión</span>
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
