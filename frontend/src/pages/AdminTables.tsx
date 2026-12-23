import { useEffect, useState } from 'react';
import { api } from '../api';
import DataGrid from '../components/DataGrid';
import PolicyEditor from '../components/PolicyEditor';
import { EmptyState, Notice, Spinner, StatusBadge } from '../components/UI';
import AuditPage from './AuditPage';
import type {
  DataRole,
  RegisteredTable,
  RowsResponse,
  SensitivityType,
  SourceTable,
  TableDetail,
  TablePolicies,
  TableSummary,
  User,
} from '../types';

type Tab = 'classification' | 'policies' | 'publish' | 'audit';
type Review = Record<number, { classification_status: string; sensitivity_code: string | null; sensitivity_level: number }>;

const emptyPolicies: TablePolicies = { table_access: [], column_policies: [], row_policies: [] };

export default function AdminTables() {
  const [summaries, setSummaries] = useState<TableSummary[]>([]);
  const [sources, setSources] = useState<SourceTable[]>([]);
  const [sourceChoice, setSourceChoice] = useState('');
  const [detail, setDetail] = useState<TableDetail | null>(null);
  const [policies, setPolicies] = useState<TablePolicies>(emptyPolicies);
  const [roles, setRoles] = useState<DataRole[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [types, setTypes] = useState<SensitivityType[]>([]);
  const [maskFunctions, setMaskFunctions] = useState<Array<{ code: string; name: string }>>([]);
  const [review, setReview] = useState<Review>({});
  const [tab, setTab] = useState<Tab>('classification');
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [previewUser, setPreviewUser] = useState('');
  const [preview, setPreview] = useState<RowsResponse | null>(null);

  useEffect(() => {
    void initialize();
  }, []);

  async function initialize() {
    setLoading(true);
    try {
      const [tableData, sourceData, roleData, userData, typeData, maskData] = await Promise.all([
        api<TableSummary[]>('/api/catalog/tables'),
        api<SourceTable[]>('/api/catalog/source-tables'),
        api<DataRole[]>('/api/admin/roles'),
        api<{ items: User[] }>('/api/admin/users'),
        api<SensitivityType[]>('/api/catalog/sensitivity-types'),
        api<Array<{ code: string; name: string }>>('/api/policies/mask-functions'),
      ]);
      setSummaries(tableData);
      setSources(sourceData);
      setRoles(roleData);
      setUsers(userData.items);
      setTypes(typeData);
      setMaskFunctions(maskData);
      const firstSource = sourceData.find((item) => !item.registered);
      if (firstSource) setSourceChoice(`${firstSource.schema_name}|${firstSource.table_name}`);
      const firstUser = userData.items.find((user) => user.system_role === 'USER');
      if (firstUser) setPreviewUser(String(firstUser.id));
      if (tableData.length) await openTable(tableData[0].table.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка загрузки');
    } finally {
      setLoading(false);
    }
  }

  async function refreshSourcesAndTables() {
    const [tableData, sourceData] = await Promise.all([
      api<TableSummary[]>('/api/catalog/tables'),
      api<SourceTable[]>('/api/catalog/source-tables'),
    ]);
    setSummaries(tableData);
    setSources(sourceData);
    const firstSource = sourceData.find((item) => !item.registered);
    setSourceChoice(firstSource ? `${firstSource.schema_name}|${firstSource.table_name}` : '');
  }

  function reviewFromDetail(value: TableDetail): Review {
    return Object.fromEntries(value.columns.map((column) => [column.id, {
      classification_status: column.classification_status === 'UNREVIEWED'
        ? (column.sensitivity_code ? 'CONFIRMED' : 'NOT_SENSITIVE')
        : column.classification_status,
      sensitivity_code: column.sensitivity_code,
      sensitivity_level: column.sensitivity_level,
    }]));
  }

  async function openTable(tableId: number) {
    setError('');
    setPreview(null);
    const [tableDetail, tablePolicies] = await Promise.all([
      api<TableDetail>(`/api/catalog/tables/${tableId}`),
      api<TablePolicies>(`/api/policies/tables/${tableId}`),
    ]);
    setDetail(tableDetail);
    setPolicies(tablePolicies);
    setReview(reviewFromDetail(tableDetail));
  }

  async function registerTable() {
    if (!sourceChoice) return;
    setWorking(true);
    setError('');
    try {
      const [schema_name, table_name] = sourceChoice.split('|');
      const registered = await api<RegisteredTable>('/api/catalog/tables', {
        method: 'POST', body: { schema_name, table_name, display_name: table_name },
      });
      await refreshSourcesAndTables();
      await openTable(registered.id);
      setNotice(`Таблица ${table_name} зарегистрирована`);
      setTab('classification');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка регистрации');
    } finally {
      setWorking(false);
    }
  }

  async function scanTable() {
    if (!detail) return;
    setWorking(true);
    setError('');
    try {
      await api(`/api/catalog/tables/${detail.table.id}/scan`, { method: 'POST' });
      await openTable(detail.table.id);
      await refreshSourcesAndTables();
      setNotice('Сканирование завершено. Проверьте предложенную классификацию.');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка сканирования');
    } finally {
      setWorking(false);
    }
  }

  async function saveReview() {
    if (!detail) return;
    setWorking(true);
    setError('');
    try {
      const updated = await api<TableDetail>(`/api/catalog/tables/${detail.table.id}/review`, {
        method: 'POST',
        body: { decisions: Object.entries(review).map(([columnId, decision]) => ({ column_id: Number(columnId), ...decision })) },
      });
      setDetail(updated);
      setReview(reviewFromDetail(updated));
      await refreshSourcesAndTables();
      setNotice('Классификация подтверждена');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка сохранения');
    } finally {
      setWorking(false);
    }
  }

  async function savePolicies(next: TablePolicies) {
    if (!detail) return;
    setWorking(true);
    setError('');
    try {
      const saved = await api<TablePolicies>(`/api/policies/tables/${detail.table.id}`, { method: 'PUT', body: next });
      setPolicies(saved);
      setPreview(null);
      setNotice('Политики доступа сохранены');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка сохранения');
    } finally {
      setWorking(false);
    }
  }

  async function loadPreview(page = 1) {
    if (!detail || !previewUser) return;
    setWorking(true);
    setError('');
    try {
      const data = await api<RowsResponse>(`/api/policies/tables/${detail.table.id}/preview?user_id=${previewUser}&page=${page}&page_size=10`);
      setPreview(data);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка предпросмотра');
    } finally {
      setWorking(false);
    }
  }

  async function togglePublication() {
    if (!detail) return;
    const action = detail.table.status === 'PUBLISHED' ? 'unpublish' : 'publish';
    setWorking(true);
    setError('');
    try {
      await api<RegisteredTable>(`/api/policies/tables/${detail.table.id}/${action}`, { method: 'POST' });
      await openTable(detail.table.id);
      await refreshSourcesAndTables();
      setNotice(action === 'publish' ? 'Таблица опубликована пользователям' : 'Публикация отключена');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка публикации');
    } finally {
      setWorking(false);
    }
  }

  async function deleteTable() {
    if (!detail) return;
    const approved = window.confirm(
      `Удалить регистрацию «${detail.table.display_name}»? Публикация, маскирующее представление и RLS-политика SDMS будут удалены. Исходная таблица и её данные останутся в PostgreSQL.`,
    );
    if (!approved) return;
    setWorking(true);
    setError('');
    try {
      await api(`/api/catalog/tables/${detail.table.id}`, { method: 'DELETE' });
      setDetail(null);
      setPolicies(emptyPolicies);
      setReview({});
      setPreview(null);
      await refreshSourcesAndTables();
      setNotice('Регистрация таблицы удалена. События сохранены в аудите.');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Ошибка удаления таблицы');
    } finally {
      setWorking(false);
    }
  }

  if (loading) return <div className="page-loading"><Spinner /></div>;
  return (
    <div className="page">
      <header className="page-header"><div><span className="eyebrow">УПРАВЛЕНИЕ ДАННЫМИ</span><h1>Таблицы и политики</h1><p>От обнаружения чувствительных полей до безопасной публикации</p></div></header>
      {error && <Notice type="error">{error}</Notice>}
      {notice && <Notice type="success">{notice}</Notice>}
      <section className="source-panel">
        <div><h3>Добавить источник</h3><p>Выберите любую таблицу из подключённой PostgreSQL-базы</p></div>
        <select value={sourceChoice} onChange={(event) => setSourceChoice(event.target.value)}>
          {sources.filter((item) => !item.registered).map((item) => <option key={`${item.schema_name}.${item.table_name}`} value={`${item.schema_name}|${item.table_name}`}>{item.schema_name}.{item.table_name}</option>)}
        </select>
        <button className="primary-button" disabled={!sourceChoice || working || !sources.some((item) => !item.registered)} onClick={() => void registerTable()}>Зарегистрировать</button>
      </section>
      <div className="tables-workspace">
        <aside className="registered-list">
          <div className="section-heading"><h3>Таблицы</h3><span>{summaries.length}</span></div>
          {summaries.map((summary) => (
            <button key={summary.table.id} className={`table-list-item ${detail?.table.id === summary.table.id ? 'active' : ''}`} onClick={() => void openTable(summary.table.id)}>
              <div><strong>{summary.table.display_name}</strong><StatusBadge status={summary.table.status} /></div>
              <span>{summary.table.schema_name}.{summary.table.table_name}</span>
              <small>{summary.sensitive_columns} чувствительных · {summary.reviewed_columns}/{summary.total_columns} проверено</small>
            </button>
          ))}
          {!summaries.length && <p className="muted">Зарегистрируйте первую таблицу</p>}
        </aside>
        <div className="table-configurator">
          {!detail ? <EmptyState title="Выберите таблицу" text="Здесь появится мастер настройки безопасности" /> : (
            <>
              <div className="config-header"><div><span className="eyebrow">{detail.table.schema_name}.{detail.table.table_name}</span><h2>{detail.table.display_name}</h2></div><div className="config-header-actions"><StatusBadge status={detail.table.status} /><button className="danger-button" disabled={working} onClick={() => void deleteTable()}>Удалить таблицу</button></div></div>
              {detail.table.last_error && <Notice type="error">{detail.table.last_error}</Notice>}
              <div className="config-tabs">
                <button className={tab === 'classification' ? 'active' : ''} onClick={() => setTab('classification')}>1. Классификация</button>
                <button className={tab === 'policies' ? 'active' : ''} onClick={() => setTab('policies')}>2. Политики</button>
                <button className={tab === 'publish' ? 'active' : ''} onClick={() => setTab('publish')}>3. Публикация</button>
                <button className={tab === 'audit' ? 'active' : ''} onClick={() => setTab('audit')}>Аудит</button>
              </div>
              {tab === 'classification' && (
                <section>
                  <div className="section-actions"><div><h3>Каталог столбцов</h3><p>Проверьте автоматические предложения перед публикацией</p></div><button className="secondary-button" disabled={working} onClick={() => void scanTable()}>{working ? <Spinner /> : 'Запустить сканирование'}</button></div>
                  <div className="table-scroll"><table className="settings-table classification-table"><thead><tr><th>Столбец</th><th>Результат анализа</th><th>Решение</th><th>Категория</th><th>Уровень</th></tr></thead><tbody>
                    {detail.columns.map((column) => <tr key={column.id}>
                      <td><strong>{column.column_name}</strong><small>{column.data_type}</small></td>
                      <td><div className="detection-result">{column.sensitivity_code ? <span className={`category category-${column.sensitivity_code.toLowerCase()}`}>{column.sensitivity_code}</span> : <span className="muted">Совпадений нет</span>}{column.detection_confidence > 0 && <small>{Math.round(column.detection_confidence * 100)}% · {column.detection_reason}</small>}</div></td>
                      <td><select value={review[column.id]?.classification_status ?? 'NOT_SENSITIVE'} onChange={(event) => setReview({ ...review, [column.id]: { ...review[column.id], classification_status: event.target.value } })}><option value="NOT_SENSITIVE">Не чувствительный</option><option value="CONFIRMED">Чувствительный</option></select></td>
                      <td><select disabled={review[column.id]?.classification_status !== 'CONFIRMED'} value={review[column.id]?.sensitivity_code ?? ''} onChange={(event) => setReview({ ...review, [column.id]: { ...review[column.id], sensitivity_code: event.target.value } })}><option value="">Выберите</option>{types.map((type) => <option key={type.code} value={type.code}>{type.code} — {type.name}</option>)}</select></td>
                      <td><input className="level-input" type="number" min="0" max="4" disabled={review[column.id]?.classification_status !== 'CONFIRMED'} value={review[column.id]?.sensitivity_level ?? 0} onChange={(event) => setReview({ ...review, [column.id]: { ...review[column.id], sensitivity_level: Number(event.target.value) } })} /></td>
                    </tr>)}
                  </tbody></table></div>
                  <div className="form-actions"><button className="primary-button" disabled={working} onClick={() => void saveReview()}>Подтвердить классификацию</button><button className="secondary-button" onClick={() => setTab('policies')}>Перейти к политикам</button></div>
                </section>
              )}
              {tab === 'policies' && <PolicyEditor detail={detail} policies={policies} onChange={setPolicies} roles={roles} users={users} maskFunctions={maskFunctions} onSave={savePolicies} saving={working} />}
              {tab === 'publish' && (
                <section>
                  <div className="publish-panel"><div><h3>Проверка от имени пользователя</h3><p>Предпросмотр применяет те же маски и правила строк, что и опубликованное представление.</p></div><div className="preview-controls"><select value={previewUser} onChange={(event) => { setPreviewUser(event.target.value); setPreview(null); }}>{users.filter((user) => user.system_role === 'USER').map((user) => <option key={user.id} value={user.id}>{user.full_name} · {user.data_role_name}</option>)}</select><button className="secondary-button" disabled={working || !previewUser} onClick={() => void loadPreview()}>Показать результат</button></div></div>
                  <DataGrid columns={detail.columns.map((column) => column.column_name)} data={preview} loading={working} onPage={(page) => void loadPreview(page)} />
                  <div className="publication-footer"><div><h3>{detail.table.status === 'PUBLISHED' ? 'Таблица доступна пользователям' : 'Готово к публикации'}</h3><p>Пользователи увидят таблицу только при наличии разрешения и правил строк.</p></div><button className={detail.table.status === 'PUBLISHED' ? 'danger-button' : 'primary-button'} disabled={working} onClick={() => void togglePublication()}>{detail.table.status === 'PUBLISHED' ? 'Отключить публикацию' : 'Опубликовать таблицу'}</button></div>
                </section>
              )}
              {tab === 'audit' && <AuditPage tableId={detail.table.id} embedded />}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
