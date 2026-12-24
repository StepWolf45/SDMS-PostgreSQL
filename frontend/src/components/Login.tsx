import { useState } from 'react';
import type { AuthResponse } from '../types';
import { api, setCsrfToken } from '../api';
import { Notice, Spinner } from './UI';

export default function Login({ onLogin }: { onLogin: (auth: AuthResponse) => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      const auth = await api<AuthResponse>('/api/auth/login', {
        method: 'POST',
        body: { username, password },
      });
      setCsrfToken(auth.csrf_token);
      onLogin(auth);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка входа');
    } finally {
      setLoading(false);
    }
  }

  function fillAccount(login: string, secret: string) {
    setUsername(login);
    setPassword(secret);
    setError('');
  }

  return (
    <div className="login-page">
      <section className="login-intro">
        <div className="login-brand"><div className="brand-mark">S</div><strong>SDMS</strong></div>
        <div className="intro-content">
          <span className="eyebrow">DATA CLASSIFICATION & MASKING</span>
          <h1>Данные доступны.<br />Лишнее — скрыто.</h1>
          <p>Единая система классификации чувствительных данных разных типов, динамической маскировки и контроля доступа для PostgreSQL.</p>
          <div className="feature-list">
            <div><span>01</span><p><strong>Обнаружение</strong>Автоматический анализ столбцов и содержимого</p></div>
            <div><span>02</span><p><strong>Разграничение</strong>Политики для ролей, пользователей и строк</p></div>
            <div><span>03</span><p><strong>Контроль</strong>Аудит каждого обращения к данным</p></div>
          </div>
        </div>
        <div className="intro-footer">PostgreSQL · Row-Level Security · Динамические представления</div>
      </section>
      <section className="login-form-section">
        <form className="login-form" onSubmit={submit}>
          <span className="eyebrow">ДОБРО ПОЖАЛОВАТЬ</span>
          <h2>Вход в систему</h2>
          <p>Используйте свою учётную запись для продолжения</p>
          {error && <Notice type="error">{error}</Notice>}
          <label>Логин<input value={username} onChange={(event) => setUsername(event.target.value)} placeholder="Введите логин" autoComplete="username" required /></label>
          <label>Пароль<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Введите пароль" autoComplete="current-password" required /></label>
          <button className="primary-button login-button" disabled={loading}>{loading ? <Spinner /> : 'Войти'}</button>
          <div className="demo-accounts">
            <span>Демонстрационные учётные записи</span>
            <button type="button" onClick={() => fillAccount('admin', 'Admin123!')}><strong>Администратор</strong><small>admin / Admin123!</small></button>
            <button type="button" onClick={() => fillAccount('operator', 'Demo123!')}><strong>Оператор</strong><small>operator / Demo123!</small></button>
            <button type="button" onClick={() => fillAccount('analyst', 'Demo123!')}><strong>Аналитик</strong><small>analyst / Demo123!</small></button>
          </div>
        </form>
      </section>
    </div>
  );
}
