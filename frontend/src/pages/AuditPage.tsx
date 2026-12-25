import { useEffect, useState } from 'react';
import { api } from '../api';
import { EmptyState, Notice, Spinner, StatusBadge } from '../components/UI';
import type { AuditResponse } from '../types';

interface SqlAuditEvent {
  id: string;
  occurred_at: string;
  username: string;
  database_name: string;
  ip_address: string | null;
  command: string;
  relation: string;
  object_type: string;
}

interface SqlAuditResponse {
  configured: boolean;
  items: SqlAuditEvent[];
  total: number;
  page: number;
  page_size: number;
}

const actionNames: Record<string, string> = {
  AUTH_LOGIN: 'Вход', AUTH_LOGOUT: 'Выход', TABLE_REGISTER: 'Регистрация таблицы',
  TABLE_SCAN: 'Сканирование', CLASSIFICATION_REVIEW: 'Проверка классификации',
  POLICIES_UPDATE: 'Изменение политик', TABLE_PUBLISH: 'Публикация',
  TABLE_UNPUBLISH: 'Отключение публикации', TABLE_DELETE: 'Удаление таблицы', DATA_READ: 'Чтение данных',
  DATA_PREVIEW: 'Предпросмотр', USER_CREATE: 'Создание пользователя',
  USER_UPDATE: 'Изменение пользователя', ROLE_CREATE: 'Создание роли', AUDIT_ARCHIVE: 'Архивация аудита',
  USER_DELETE: 'Удаление пользователя', DATABASE_ACCESS_RESET: 'Выдача SQL-доступа',
};

export default function AuditPage({ tableId, embedded = false }: { tableId?: number; embedded?: boolean }) {
  const [data, setData] = useState<AuditResponse | null>(null);
  const [sqlData, setSqlData] = useState<SqlAuditResponse | null>(null);
  const [sqlLoading, setSqlLoading] = useState(true);
  const [sqlRelation, setSqlRelation] = useState('');
  const [showSql, setShowSql] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [filters, setFilters] = useState({ username: '', action: '', category: '', date_from: '', date_to: '', include_archived: false });
  const [applied, setApplied] = useState(filters);

  useEffect(() => { void load(1); void loadSql(1); }, [tableId, applied]);

  async function load(page = 1) {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ page: String(page), page_size: '25' });
      if (tableId) params.set('table_id', String(tableId));
      Object.entries(applied).forEach(([key, value]) => {
        if (typeof value === 'string' && value) params.set(key, value);
        if (typeof value === 'boolean') params.set(key, String(value));
      });
      setData(await api<AuditResponse>(`/api/audit?${params}`));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка загрузки аудита');
    } finally {
      setLoading(false);
    }
  }

  async function loadSql(page = 1) {
    setSqlLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: '25' });
      if (sqlRelation) params.set('relation', sqlRelation);
      setSqlData(await api<SqlAuditResponse>(`/api/audit/sql?${params}`));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка загрузки SQL-аудита');
    } finally {
      setSqlLoading(false);
    }
  }

  async function archive() {
    setError('');
    try {
      await api<{ archived: number }>('/api/audit/archive', { method: 'POST' });
      setFilters({ ...filters, include_archived: true });
      setApplied({ ...filters, include_archived: true });
      await load(1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка архивации');
    }
  }

  return (
    <div className={embedded ? 'embedded-audit' : 'page'}>
      {!embedded && <header className="page-header"><div><span className="eyebrow">КОНТРОЛЬ ДОСТУПА</span><h1>Журнал аудита</h1><p>Кто, когда и к каким данным обращался</p></div><button className="secondary-button" onClick={() => void archive()}>Архивировать старые события</button></header>}
      {error && <Notice type="error">{error}</Notice>}
      <section className="audit-filters">
        <label>Пользователь<input value={filters.username} placeholder="Например, operator" onChange={(event) => setFilters({ ...filters, username: event.target.value })} /></label>
        <label>Действие<select value={filters.action} onChange={(event) => setFilters({ ...filters, action: event.target.value })}><option value="">Все действия</option>{Object.entries(actionNames).map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select></label>
        <label>Категория<select value={filters.category} onChange={(event) => setFilters({ ...filters, category: event.target.value })}><option value="">Все категории</option><option>PII</option><option>PHI</option><option>FIN</option><option>AUTH</option><option>COMMERCIAL</option></select></label>
        <label>С<input type="date" value={filters.date_from} onChange={(event) => setFilters({ ...filters, date_from: event.target.value })} /></label>
        <label>По<input type="date" value={filters.date_to} onChange={(event) => setFilters({ ...filters, date_to: event.target.value })} /></label>
        <label className="checkbox-label"><input type="checkbox" checked={filters.include_archived} onChange={(event) => setFilters({ ...filters, include_archived: event.target.checked })} />Включая архив</label>
        <button className="primary-button" onClick={() => setApplied({ ...filters })}>Применить</button>
      </section>
      {loading ? <div className="page-loading"><Spinner /></div> : data?.items.length === 0 ? <EmptyState title="События не найдены" text="Измените условия фильтрации" /> : (
        <div className="table-scroll"><table className="settings-table audit-table"><thead><tr><th>Время</th><th>Пользователь</th><th>Действие</th><th>Таблица</th><th>Результат</th><th>Детали</th></tr></thead><tbody>
          {data?.items.map((event) => <tr key={event.id}><td>{new Date(event.occurred_at).toLocaleString('ru-RU')}<small>#{event.id}</small></td><td><strong>{event.username}</strong><small>{event.ip_address}</small></td><td>{actionNames[event.action] ?? event.action}</td><td>{event.table_name ?? '—'}</td><td><StatusBadge status={event.outcome} /></td><td><details><summary>Подробнее</summary><pre>{JSON.stringify(event.details, null, 2)}</pre><small>Request ID: {event.request_id}</small></details></td></tr>)}
        </tbody></table></div>
      )}
      {data && data.total > 25 && <div className="pagination"><span>Всего событий: {data.total}</span><div><button className="secondary-button" disabled={data.page === 1} onClick={() => void load(data.page - 1)}>Назад</button><button className="secondary-button" disabled={data.page * data.page_size >= data.total} onClick={() => void load(data.page + 1)}>Далее</button></div></div>}
      <section className="panel sql-audit-panel">
        <div className="section-heading"><div><h3>SQL аудит PostgreSQL</h3><p>Чтение защищённых представлений через pgAdmin и других SQL-клиентов</p></div><button className="secondary-button" onClick={() => setShowSql(!showSql)}>{showSql ? 'Скрыть' : 'Показать'}</button></div>
        {showSql && <>
          <div className="audit-filters"><label>Представление<input value={sqlRelation} placeholder="public__clients" onChange={(event) => setSqlRelation(event.target.value)} /></label><button className="primary-button" onClick={() => void loadSql(1)}>Применить</button></div>
          {sqlLoading ? <div className="page-loading"><Spinner /></div> : !sqlData?.configured ? <EmptyState title="pgAudit не настроен" text="Проверьте путь к CSV-журналу PostgreSQL" /> : sqlData.items.length === 0 ? <EmptyState title="SQL-события не найдены" text="Выполните чтение защищённого представления через pgAdmin" /> : (
            <div className="table-scroll"><table className="settings-table audit-table"><thead><tr><th>Время</th><th>Роль</th><th>Команда</th><th>Представление</th><th>IP</th></tr></thead><tbody>
              {sqlData.items.map((event) => <tr key={event.id}><td>{event.occurred_at}</td><td><strong>{event.username}</strong><small>{event.database_name}</small></td><td>{event.command}<small>{event.object_type}</small></td><td>{event.relation}</td><td>{event.ip_address ?? '—'}</td></tr>)}
            </tbody></table></div>
          )}
          {sqlData && sqlData.total > 25 && <div className="pagination"><span>Всего событий: {sqlData.total}</span><div><button className="secondary-button" disabled={sqlData.page === 1} onClick={() => void loadSql(sqlData.page - 1)}>Назад</button><button className="secondary-button" disabled={sqlData.page * sqlData.page_size >= sqlData.total} onClick={() => void loadSql(sqlData.page + 1)}>Далее</button></div></div>}
        </>}
      </section>
    </div>
  );
}
