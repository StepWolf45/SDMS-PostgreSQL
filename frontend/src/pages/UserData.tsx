import { useEffect, useState } from 'react';
import { api } from '../api';
import DataGrid from '../components/DataGrid';
import { EmptyState, Notice, Spinner } from '../components/UI';
import type { RegisteredTable, RowsResponse, TableDetail } from '../types';

interface DirectAccessGuide {
  role_name: string;
  database_name: string;
  views: Array<{ schema_name: string; table_name: string; view_schema: string; view_name: string }>;
}

export default function UserData() {
  const [tables, setTables] = useState<RegisteredTable[]>([]);
  const [detail, setDetail] = useState<TableDetail | null>(null);
  const [rows, setRows] = useState<RowsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [rowsLoading, setRowsLoading] = useState(false);
  const [error, setError] = useState('');
  const [guide, setGuide] = useState<DirectAccessGuide | null>(null);
  const [showGuide, setShowGuide] = useState(true);

  useEffect(() => { void initialize(); }, []);

  async function initialize() {
    setLoading(true);
    try {
      const [items, accessGuide] = await Promise.all([
        api<RegisteredTable[]>('/api/data/tables'),
        api<DirectAccessGuide>('/api/data/direct-access'),
      ]);
      setTables(items);
      setGuide(accessGuide);
      if (items.length) await openTable(items[0].id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка загрузки');
    } finally {
      setLoading(false);
    }
  }

  async function openTable(tableId: number) {
    setRowsLoading(true);
    setError('');
    try {
      const [tableDetail, tableRows] = await Promise.all([
        api<TableDetail>(`/api/data/tables/${tableId}`),
        api<RowsResponse>(`/api/data/tables/${tableId}/rows?page=1&page_size=15`),
      ]);
      setDetail(tableDetail);
      setRows(tableRows);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка чтения таблицы');
    } finally {
      setRowsLoading(false);
    }
  }

  async function loadPage(page: number) {
    if (!detail) return;
    setRowsLoading(true);
    try {
      setRows(await api<RowsResponse>(`/api/data/tables/${detail.table.id}/rows?page=${page}&page_size=15`));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка чтения');
    } finally {
      setRowsLoading(false);
    }
  }

  if (loading) return <div className="page-loading"><Spinner /></div>;
  return (
    <div className="page">
      <header className="page-header"><div><span className="eyebrow">РАБОТА С ДАННЫМИ</span><h1>Доступные таблицы</h1><p>Отображение с учётом назначенных администратором политик</p></div></header>
      {error && <Notice type="error">{error}</Notice>}
      {!tables.length ? <EmptyState title="Администратор ещё не подготовил данные" text="После настройки и публикации таблицы они появятся на этом экране автоматически" /> : (
        <div className="user-data-layout">
          <aside className="available-tables"><h3>Опубликованные таблицы</h3>{tables.map((table) => <button key={table.id} className={detail?.table.id === table.id ? 'active' : ''} onClick={() => void openTable(table.id)}><strong>{table.display_name}</strong><span>{table.schema_name}.{table.table_name}</span></button>)}</aside>
          <section className="user-table-panel">
            {detail && <><div className="config-header"><div><span className="eyebrow">БЕЗОПАСНОЕ ПРЕДСТАВЛЕНИЕ</span><h2>{detail.table.display_name}</h2></div><div className="category-list">{Array.from(new Set(detail.columns.map((column) => column.sensitivity_code).filter(Boolean))).map((code) => <span key={code} className={`category category-${String(code).toLowerCase()}`}>{code}</span>)}</div></div><div className="data-notice">Значения маскируются и фильтруются на уровне PostgreSQL. Каждое чтение фиксируется в аудите.</div><DataGrid columns={detail.columns.map((column) => column.column_name)} data={rows} loading={rowsLoading} onPage={(page) => void loadPage(page)} /></>}
          </section>
        </div>
      )}
      {guide && tables.length > 0 && <section className="panel">
        <div className="section-heading"><div><h3>Подключение через pgAdmin</h3><p>Те же права и маскировка, что в веб-просмотре</p></div><button className="secondary-button" onClick={() => setShowGuide(!showGuide)}>{showGuide ? 'Скрыть инструкцию' : 'Показать инструкцию'}</button></div>
        {showGuide && <>
          <ol>
            <li>Попросите администратора выдать вам SQL-роль и пароль на странице «Пользователи».</li>
            <li>Создайте новое подключение в pgAdmin. Хост и порт уточните у администратора. База данных: <code>{guide.database_name}</code>. Имя пользователя: <code>{guide.role_name}</code>. Пароль — выданный администратором.</li>
            <li>Откройте <strong>Query Tool</strong> и выполните запрос для нужной таблицы. Исходная схема и значения исходных таблиц будут недоступны.</li>
          </ol>
          {guide.views.map((view) => <div key={`${view.schema_name}.${view.table_name}`}><strong>{view.schema_name}.{view.table_name}</strong><pre>{`SELECT * FROM "${view.view_schema}"."${view.view_name}" LIMIT 100;`}</pre></div>)}
        </>}
      </section>}
    </div>
  );
}
