import type { ReactNode } from 'react';
import type { User } from '../types';

interface LayoutProps {
  user: User;
  active: string;
  onNavigate: (page: string) => void;
  onLogout: () => void;
  children: ReactNode;
}

export default function Layout({ user, active, onNavigate, onLogout, children }: LayoutProps) {
  const links = user.system_role === 'ADMIN'
    ? [
        { id: 'tables', label: 'Таблицы', hint: 'Классификация и доступ' },
        { id: 'connection', label: 'Подключение', hint: 'PostgreSQL-источник' },
        { id: 'users', label: 'Пользователи', hint: 'Учётные записи и роли' },
        { id: 'audit', label: 'Аудит', hint: 'Журнал событий' },
      ]
    : [{ id: 'data', label: 'Мои данные', hint: 'Доступные таблицы' }];
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">S</div>
          <div><strong>SDMS</strong><span>Защита данных</span></div>
        </div>
        <div className="nav-caption">РАБОЧАЯ ОБЛАСТЬ</div>
        <nav>
          {links.map((link) => (
            <button
              key={link.id}
              className={`nav-link ${active === link.id ? 'active' : ''}`}
              onClick={() => onNavigate(link.id)}
            >
              <span className="nav-square" />
              <span>{link.label}<small>{link.hint}</small></span>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="security-note"><span className="security-dot" />Контур PostgreSQL</div>
          <div className="profile">
            <div className="avatar">{user.full_name.slice(0, 1)}</div>
            <div><strong>{user.full_name}</strong><span>{user.system_role === 'ADMIN' ? 'Администратор' : user.data_role_name ?? 'Пользователь'}</span></div>
          </div>
          <button className="logout-button" onClick={onLogout}>Выйти из системы</button>
        </div>
      </aside>
      <main className="main-content">{children}</main>
    </div>
  );
}
