import { useEffect, useState } from 'react';
import { api } from '../api';
import { Notice, Spinner } from '../components/UI';
import type { DataRole, User } from '../types';

interface DirectAccess {
  role_name: string;
  database_name: string;
  password: string;
  views: Array<{ schema_name: string; table_name: string; view_schema: string; view_name: string }>;
}

export default function AdminUsers() {
  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<DataRole[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [databaseAccess, setDatabaseAccess] = useState<DirectAccess | null>(null);
  const [form, setForm] = useState({ username: '', password: '', full_name: '', system_role: 'USER', data_role_id: '' });
  const [roleForm, setRoleForm] = useState({ name: '', description: '' });

  useEffect(() => { void load(); }, []);

  async function load() {
    setLoading(true);
    try {
      const [userData, roleData] = await Promise.all([
        api<{ items: User[] }>('/api/admin/users'),
        api<DataRole[]>('/api/admin/roles'),
      ]);
      setUsers(userData.items);
      setRoles(roleData);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка загрузки');
    } finally {
      setLoading(false);
    }
  }

  async function createUser(event: React.FormEvent) {
    event.preventDefault();
    setWorking(true);
    setError('');
    try {
      await api('/api/admin/users', {
        method: 'POST',
        body: { ...form, data_role_id: form.data_role_id ? Number(form.data_role_id) : null },
      });
      setForm({ username: '', password: '', full_name: '', system_role: 'USER', data_role_id: '' });
      await load();
      setNotice('Пользователь создан');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка создания');
    } finally {
      setWorking(false);
    }
  }

  async function createRole(event: React.FormEvent) {
    event.preventDefault();
    setWorking(true);
    setError('');
    try {
      await api('/api/admin/roles', { method: 'POST', body: roleForm });
      setRoleForm({ name: '', description: '' });
      await load();
      setNotice('Роль доступа создана');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка создания роли');
    } finally {
      setWorking(false);
    }
  }

  async function updateUser(userId: number, payload: { data_role_id?: number | null; is_active?: boolean; password?: string }) {
    setWorking(true);
    setError('');
    try {
      await api(`/api/admin/users/${userId}`, { method: 'PATCH', body: payload });
      await load();
      setNotice('Настройки пользователя обновлены');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка обновления');
    } finally {
      setWorking(false);
    }
  }

  function resetPassword(userId: number) {
    const password = window.prompt('Новый пароль (не менее 8 символов)');
    if (password) void updateUser(userId, { password });
  }

  async function createDatabaseAccess(userId: number) {
    setWorking(true);
    setError('');
    try {
      const result = await api<DirectAccess>(`/api/admin/users/${userId}/database-access`, { method: 'POST' });
      setDatabaseAccess(result);
      setNotice('SQL-доступ выдан. Сохраните новый пароль PostgreSQL.');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка выдачи SQL-доступа');
    } finally {
      setWorking(false);
    }
  }

  if (loading) return <div className="page-loading"><Spinner /></div>;
  return (
    <div className="page">
      <header className="page-header"><div><span className="eyebrow">АДМИНИСТРИРОВАНИЕ</span><h1>Пользователи и роли</h1><p>Учётные записи, роли доступа и состояние аккаунтов</p></div></header>
      {error && <Notice type="error">{error}</Notice>}{notice && <Notice type="success">{notice}</Notice>}
      <div className="admin-grid">
        <section className="panel wide-panel"><div className="section-heading"><div><h3>Учётные записи</h3><p>{users.length} пользователей</p></div></div><div className="table-scroll"><table className="settings-table"><thead><tr><th>Пользователь</th><th>Тип</th><th>Роль доступа</th><th>Состояние</th><th>Действия</th></tr></thead><tbody>
          {users.map((user) => <tr key={user.id}><td><strong>{user.full_name}</strong><small>{user.username}</small></td><td>{user.system_role === 'ADMIN' ? 'Администратор' : 'Пользователь'}</td><td><select disabled={user.system_role === 'ADMIN' || working} value={user.data_role_id ?? ''} onChange={(event) => void updateUser(user.id, { data_role_id: event.target.value ? Number(event.target.value) : null })}><option value="">Без роли</option>{roles.map((role) => <option key={role.id} value={role.id}>{role.name}</option>)}</select></td><td><span className={`account-state ${user.is_active ? 'active' : ''}`}>{user.is_active ? 'Активен' : 'Заблокирован'}</span></td><td><div className="inline-actions"><button className="secondary-button" onClick={() => resetPassword(user.id)}>Сбросить пароль</button>{user.system_role !== 'ADMIN' && user.is_active && <button className="secondary-button" disabled={working} onClick={() => void createDatabaseAccess(user.id)}>SQL доступ</button>}{user.system_role !== 'ADMIN' && <button className={user.is_active ? 'danger-button' : 'secondary-button'} disabled={working} onClick={() => void updateUser(user.id, { is_active: !user.is_active })}>{user.is_active ? 'Блокировать' : 'Разблокировать'}</button>}</div></td></tr>)}
        </tbody></table></div></section>
        <section className="panel"><h3>Новый пользователь</h3><form className="stack-form" onSubmit={createUser}><label>ФИО<input required minLength={2} value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} /></label><label>Логин<input required pattern="[A-Za-z0-9_.\-]+" value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} /></label><label>Пароль<input required minLength={8} type="password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} /></label><label>Тип учётной записи<select value={form.system_role} onChange={(event) => setForm({ ...form, system_role: event.target.value })}><option value="USER">Пользователь</option><option value="ADMIN">Администратор</option></select></label><label>Роль доступа<select value={form.data_role_id} onChange={(event) => setForm({ ...form, data_role_id: event.target.value })}><option value="">Без роли</option>{roles.map((role) => <option key={role.id} value={role.id}>{role.name}</option>)}</select></label><button className="primary-button" disabled={working}>Создать пользователя</button></form></section>
        <section className="panel"><h3>Новая роль доступа</h3><form className="stack-form" onSubmit={createRole}><label>Название<input required minLength={2} value={roleForm.name} onChange={(event) => setRoleForm({ ...roleForm, name: event.target.value })} /></label><label>Описание<textarea value={roleForm.description} onChange={(event) => setRoleForm({ ...roleForm, description: event.target.value })} /></label><button className="secondary-button" disabled={working}>Создать роль</button></form><div className="role-list">{roles.map((role) => <div key={role.id}><strong>{role.name}</strong><p>{role.description}</p></div>)}</div></section>
      </div>
      {databaseAccess && <section className="panel wide-panel">
        <div className="section-heading"><div><h3>Доступ к PostgreSQL через pgAdmin</h3><p>Используйте отдельную login-роль. Пароль сайта для этого подключения не нужен.</p></div><button className="secondary-button" onClick={() => setDatabaseAccess(null)}>Скрыть</button></div>
        <p><strong>База данных:</strong> <code>{databaseAccess.database_name}</code></p>
        <p><strong>Роль:</strong> <code>{databaseAccess.role_name}</code></p>
        <p><strong>Новый пароль PostgreSQL:</strong> <code>{databaseAccess.password}</code></p>
        <p><small>Предыдущий SQL-пароль этой роли перестал работать. Сохраните новый пароль в менеджере паролей.</small></p>
        {databaseAccess.views.length > 0 ? databaseAccess.views.map((view) => <pre key={`${view.view_schema}.${view.view_name}`}>{`SELECT * FROM "${view.view_schema}"."${view.view_name}" LIMIT 100;`}</pre>) : <p>После публикации таблицы нажмите «SQL доступ» повторно, чтобы получить готовый запрос.</p>}
      </section>}
    </div>
  );
}
