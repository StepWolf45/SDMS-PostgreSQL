import { useEffect, useState } from 'react';
import { api, setCsrfToken } from './api';
import Layout from './components/Layout';
import Login from './components/Login';
import { Spinner } from './components/UI';
import AdminTables from './pages/AdminTables';
import AdminUsers from './pages/AdminUsers';
import AuditPage from './pages/AuditPage';
import ConnectionPage from './pages/ConnectionPage';
import UserData from './pages/UserData';
import type { AuthResponse } from './types';

export default function App() {
  const [auth, setAuth] = useState<AuthResponse | null>(null);
  const [checking, setChecking] = useState(true);
  const [page, setPage] = useState('data');

  useEffect(() => {
    api<AuthResponse>('/api/auth/me')
      .then((response) => {
        setCsrfToken(response.csrf_token);
        setAuth(response);
        setPage(response.user.system_role === 'ADMIN' ? 'tables' : 'data');
      })
      .catch(() => setCsrfToken(''))
      .finally(() => setChecking(false));
  }, []);

  function onLogin(response: AuthResponse) {
    setAuth(response);
    setPage(response.user.system_role === 'ADMIN' ? 'tables' : 'data');
  }

  async function logout() {
    try { await api('/api/auth/logout', { method: 'POST' }); } finally {
      setCsrfToken('');
      setAuth(null);
    }
  }

  if (checking) return <div className="initial-loading"><div className="brand-mark">S</div><Spinner /></div>;
  if (!auth) return <Login onLogin={onLogin} />;
  return (
    <Layout user={auth.user} active={page} onNavigate={setPage} onLogout={() => void logout()}>
      {page === 'tables' && <AdminTables />}
      {page === 'users' && <AdminUsers />}
      {page === 'audit' && <AuditPage />}
      {page === 'connection' && <ConnectionPage />}
      {page === 'data' && <UserData />}
    </Layout>
  );
}
