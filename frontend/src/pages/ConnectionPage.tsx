import { useEffect, useState } from 'react';
import { api } from '../api';
import { Notice, Spinner } from '../components/UI';
import type { ConnectionResponse } from '../types';

const initialForm = {
  name: 'Внешняя PostgreSQL',
  host: 'host.docker.internal',
  port: 5432,
  database_name: 'sdms',
  admin_username: 'sdms_admin',
  admin_password: '',
  runtime_password: '',
  sslmode: 'prefer',
};

export default function ConnectionPage() {
  const [form, setForm] = useState(initialForm);
  const [current, setCurrent] = useState<ConnectionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState<'test' | 'connect' | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [version, setVersion] = useState('');

  useEffect(() => {
    api<ConnectionResponse | { configured: false }>('/api/admin/connection')
      .then((result) => {
        if (result.configured) {
          const connection = result as ConnectionResponse;
          setCurrent(connection);
          setForm({
            ...initialForm,
            name: connection.name,
            host: connection.host,
            port: connection.port,
            database_name: connection.database_name,
            admin_username: connection.admin_username,
            sslmode: connection.sslmode,
          });
        }
      })
      .catch((reason) => setError(reason instanceof Error ? reason.message : 'Ошибка загрузки'))
      .finally(() => setLoading(false));
  }, []);

  async function testConnection() {
    setWorking('test');
    setError('');
    setNotice('');
    setVersion('');
    try {
      const result = await api<{ success: boolean; version: string }>('/api/admin/connection/test', { method: 'POST', body: form });
      setVersion(result.version);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка проверки');
    } finally {
      setWorking(null);
    }
  }

  async function connect(event: React.FormEvent) {
    event.preventDefault();
    setWorking('connect');
    setError('');
    setNotice('');
    setVersion('');
    try {
      const result = await api<ConnectionResponse>('/api/admin/connection', { method: 'PUT', body: form });
      setCurrent(result);
      setForm({ ...form, admin_password: '', runtime_password: '' });
      setNotice('PostgreSQL подключён и подготовлен. Теперь можно зарегистрировать таблицы на странице «Таблицы».');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка подключения');
    } finally {
      setWorking(null);
    }
  }

  async function disconnect() {
    if (!window.confirm('Отключить внешнюю базу и вернуться к демонстрационной? Активные публикации будут сняты.')) return;
    setWorking('connect');
    setError('');
    try {
      await api('/api/admin/connection', { method: 'DELETE' });
      setCurrent(null);
      setForm(initialForm);
      setNotice('Внешняя база отключена. Активен демонстрационный источник.');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка отключения');
    } finally {
      setWorking(null);
    }
  }

  if (loading) return <div className="page-loading"><Spinner /></div>;
  return (
    <div className="page">
      <header className="page-header"><div><span className="eyebrow">ИСТОЧНИК ДАННЫХ</span><h1>Подключение PostgreSQL</h1><p>Одно активное подключение для анализа и безопасной публикации таблиц</p></div></header>
      {error && <Notice type="error">{error}</Notice>}
      {notice && <Notice type="success">{notice}</Notice>}
      {version && <Notice type="success">Подключение успешно: {version}</Notice>}
      {current && <section className="connection-status"><div><span className="security-dot" /><strong>{current.name}</strong><p>{current.admin_username}@{current.host}:{current.port}/{current.database_name}</p></div><span className="status status-published">{current.status}</span><button className="danger-button" disabled={working !== null} onClick={() => void disconnect()}>Отключить</button></section>}
      <div className="connection-layout">
        <section className="panel"><h3>Параметры подключения</h3><p>Пароли используются только для подключения и хранятся в зашифрованном виде.</p><form className="stack-form" onSubmit={connect}>
          <label>Название<input required minLength={2} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
          <div className="form-grid-2"><label>Хост<input required value={form.host} onChange={(event) => setForm({ ...form, host: event.target.value })} placeholder="host.docker.internal" /></label><label>Порт<input required type="number" min="1" max="65535" value={form.port} onChange={(event) => setForm({ ...form, port: Number(event.target.value) })} /></label></div>
          <label>База данных<input required value={form.database_name} onChange={(event) => setForm({ ...form, database_name: event.target.value })} /></label>
          <label>Административный пользователь<input required value={form.admin_username} onChange={(event) => setForm({ ...form, admin_username: event.target.value })} /></label>
          <label>Пароль администратора<input required type="password" autoComplete="new-password" value={form.admin_password} onChange={(event) => setForm({ ...form, admin_password: event.target.value })} /></label>
          <label>Пароль роли sdms_runtime<input required minLength={8} type="password" autoComplete="new-password" value={form.runtime_password} onChange={(event) => setForm({ ...form, runtime_password: event.target.value })} /><small>Используется для безопасных представлений, не для входа в приложение</small></label>
          <label>SSL-режим<select value={form.sslmode} onChange={(event) => setForm({ ...form, sslmode: event.target.value })}><option value="prefer">prefer</option><option value="require">require</option><option value="verify-ca">verify-ca</option><option value="verify-full">verify-full</option><option value="disable">disable</option><option value="allow">allow</option></select></label>
          <div className="form-actions"><button type="button" className="secondary-button" disabled={working !== null} onClick={() => void testConnection()}>{working === 'test' ? <Spinner /> : 'Проверить подключение'}</button><button className="primary-button" disabled={working !== null}>{working === 'connect' ? <Spinner /> : 'Проверить и подключить'}</button></div>
        </form></section>
        <aside className="panel"><h3>Что происходит при подключении</h3><div className="connection-steps"><div><span>01</span><p><strong>Проверка доступа</strong>Версия PostgreSQL и параметры входа</p></div><div><span>02</span><p><strong>Подготовка ролей</strong>sdms_runtime и sdms_view_owner</p></div><div><span>03</span><p><strong>Установка схемы</strong>Функции маскировки, RLS и HMAC-ключ</p></div><div><span>04</span><p><strong>Выбор таблиц</strong>Регистрация на странице «Таблицы»</p></div></div><Notice type="info">Одновременно активен один источник. При смене базы текущие публикации снимаются, а пользователи не видят таблицы предыдущего подключения.</Notice><Notice type="info">Для базы на этом Windows-компьютере используйте хост <code>host.docker.internal</code>. Пользователь PostgreSQL должен иметь права на создание ролей, схем и расширений.</Notice></aside>
      </div>
    </div>
  );
}
