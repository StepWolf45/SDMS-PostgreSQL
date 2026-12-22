import { useMemo, useState } from 'react';
import type { DataRole, RowPolicy, TableColumn, TableDetail, TablePolicies, User } from '../types';
import { Spinner } from './UI';

interface PolicyEditorProps {
  detail: TableDetail;
  policies: TablePolicies;
  onChange: (policies: TablePolicies) => void;
  roles: DataRole[];
  users: User[];
  maskFunctions: Array<{ code: string; name: string }>;
  onSave: (policies: TablePolicies) => Promise<void>;
  saving: boolean;
}

export default function PolicyEditor({ detail, policies, onChange, roles, users, maskFunctions, onSave, saving }: PolicyEditorProps) {
  const [scope, setScope] = useState(roles[0] ? `role:${roles[0].id}` : users[0] ? `user:${users[0].id}` : '');
  const [roleId, userId] = useMemo(() => {
    const [kind, id] = scope.split(':');
    return [kind === 'role' ? Number(id) : null, kind === 'user' ? Number(id) : null];
  }, [scope]);
  const sensitiveColumns = detail.columns.filter((column) => column.sensitivity_code);
  const tableAccess = policies.table_access.find((policy) => policy.role_id === roleId && policy.user_id === userId);
  const scopeRows = policies.row_policies.filter((policy) => policy.role_id === roleId && policy.user_id === userId);

  function columnPolicy(columnId: number) {
    return policies.column_policies.find((policy) => policy.column_id === columnId && policy.role_id === roleId && policy.user_id === userId);
  }

  function setTableAccess(allowed: boolean) {
    const next = { role_id: roleId, user_id: userId, allowed };
    const without = policies.table_access.filter((policy) => policy.role_id !== roleId || policy.user_id !== userId);
    onChange({ ...policies, table_access: [...without, next] });
  }

  function updateColumn(column: TableColumn, values: { mode?: string; mask?: string; params?: Record<string, unknown> }) {
    const current = columnPolicy(column.id);
    const mode = (values.mode ?? current?.access_mode ?? 'MASK') as 'ORIGINAL' | 'MASK' | 'HIDE';
    const mask = mode === 'MASK' ? (values.mask ?? current?.mask_function ?? 'FULL') : null;
    const nextPolicy = {
      column_id: column.id,
      role_id: roleId,
      user_id: userId,
      access_mode: mode,
      mask_function: mask,
      mask_params: values.params ?? current?.mask_params ?? {},
    };
    const without = policies.column_policies.filter((policy) => !(policy.column_id === column.id && policy.role_id === roleId && policy.user_id === userId));
    onChange({ ...policies, column_policies: [...without, nextPolicy] });
  }

  function updateRow(index: number, values: Partial<RowPolicy>) {
    const actualIndex = policies.row_policies.findIndex((policy) => policy === scopeRows[index]);
    const next = [...policies.row_policies];
    next[actualIndex] = { ...next[actualIndex], ...values };
    onChange({ ...policies, row_policies: next });
  }

  function removeRow(index: number) {
    const actualIndex = policies.row_policies.findIndex((policy) => policy === scopeRows[index]);
    onChange({ ...policies, row_policies: policies.row_policies.filter((_, itemIndex) => itemIndex !== actualIndex) });
  }

  function addRow() {
    const column = detail.columns.find((item) => !item.sensitivity_code) ?? detail.columns[0];
    onChange({
      ...policies,
      row_policies: [...policies.row_policies, { column_id: column?.id ?? null, role_id: roleId, user_id: userId, operator: 'EQ', value: '' }],
    });
  }

  async function save() {
    const sanitized: TablePolicies = {
      ...policies,
      row_policies: policies.row_policies.map((policy) => ({
        ...policy,
        column_id: policy.operator === 'ALL' ? null : policy.column_id,
        value: policy.operator === 'ALL' || ['CURRENT_USER', 'IS_NULL', 'IS_NOT_NULL'].includes(policy.operator)
          ? null
          : policy.operator === 'IN' && !Array.isArray(policy.value)
            ? String(policy.value ?? '').split(',').map((item) => item.trim()).filter(Boolean)
            : policy.value,
      })),
    };
    await onSave(sanitized);
  }

  return (
    <section className="policy-editor">
      <div className="scope-bar">
        <div><span className="eyebrow">ОБЛАСТЬ ПОЛИТИКИ</span><h3>{roleId ? 'Правило роли' : 'Индивидуальное исключение'}</h3></div>
        <select value={scope} onChange={(event) => setScope(event.target.value)}>
          <optgroup label="Роли">{roles.map((role) => <option key={role.id} value={`role:${role.id}`}>{role.name}</option>)}</optgroup>
          <optgroup label="Пользователи">{users.filter((user) => user.system_role === 'USER').map((user) => <option key={user.id} value={`user:${user.id}`}>{user.full_name}</option>)}</optgroup>
        </select>
      </div>
      <label className="toggle-row"><input type="checkbox" checked={tableAccess?.allowed ?? false} onChange={(event) => setTableAccess(event.target.checked)} /><span><strong>Доступ к таблице разрешён</strong><small>Индивидуальное правило имеет приоритет над ролью</small></span></label>
      <h4>Доступ и маскировка столбцов</h4>
      <div className="table-scroll">
        <table className="settings-table">
          <thead><tr><th>Столбец</th><th>Категория</th><th>Режим</th><th>Маска</th><th>Параметры</th></tr></thead>
          <tbody>{sensitiveColumns.map((column) => {
            const policy = columnPolicy(column.id);
            const mode = policy?.access_mode ?? 'MASK';
            const mask = policy?.mask_function ?? 'FULL';
            return <tr key={column.id}>
              <td><strong>{column.column_name}</strong><small>{column.data_type}</small></td>
              <td><span className={`category category-${column.sensitivity_code?.toLowerCase()}`}>{column.sensitivity_code}</span></td>
              <td><select value={mode} onChange={(event) => updateColumn(column, { mode: event.target.value })}><option value="MASK">Маскировать</option><option value="ORIGINAL">Исходное значение</option><option value="HIDE">Скрыть</option></select></td>
              <td><select disabled={mode !== 'MASK'} value={mask} onChange={(event) => updateColumn(column, { mask: event.target.value })}>{maskFunctions.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}</select></td>
              <td>{mode === 'MASK' && mask === 'PARTIAL' && <div className="param-inputs"><input type="number" min="0" value={Number(policy?.mask_params.keep_start ?? 1)} onChange={(event) => updateColumn(column, { params: { ...policy?.mask_params, keep_start: Number(event.target.value) } })} /><input type="number" min="0" value={Number(policy?.mask_params.keep_end ?? 0)} onChange={(event) => updateColumn(column, { params: { ...policy?.mask_params, keep_end: Number(event.target.value) } })} /></div>}{mode === 'MASK' && mask === 'DATE_SHIFT' && <input type="number" value={Number(policy?.mask_params.days ?? 0)} onChange={(event) => updateColumn(column, { params: { days: Number(event.target.value) } })} />}{mode === 'MASK' && ['HASH', 'PSEUDONYM'].includes(mask) && <input value={String(policy?.mask_params.salt ?? 'sdms')} onChange={(event) => updateColumn(column, { params: { salt: event.target.value } })} />}</td>
            </tr>;
          })}</tbody>
        </table>
      </div>
      <div className="row-rules-heading"><div><h4>Видимость строк</h4><p>Все условия внутри области применяются одновременно. Без правил строки скрыты.</p></div><button className="secondary-button" onClick={addRow}>Добавить условие</button></div>
      {scopeRows.map((policy, index) => (
        <div className="row-rule" key={`${scope}-${index}`}>
          <select value={policy.operator} onChange={(event) => updateRow(index, { operator: event.target.value, value: event.target.value === 'ALL' ? null : policy.value })}><option value="ALL">Все строки</option><option value="EQ">Равно</option><option value="NE">Не равно</option><option value="IN">В списке</option><option value="CURRENT_USER">ID текущего пользователя</option><option value="IS_NULL">Пусто</option><option value="IS_NOT_NULL">Не пусто</option><option value="GT">Больше</option><option value="GE">Больше или равно</option><option value="LT">Меньше</option><option value="LE">Меньше или равно</option></select>
          {policy.operator !== 'ALL' && <select value={policy.column_id ?? ''} onChange={(event) => updateRow(index, { column_id: Number(event.target.value) })}>{detail.columns.map((column) => <option key={column.id} value={column.id}>{column.column_name}</option>)}</select>}
          {!['ALL', 'CURRENT_USER', 'IS_NULL', 'IS_NOT_NULL'].includes(policy.operator) && <input placeholder={policy.operator === 'IN' ? 'Значение 1, значение 2' : 'Значение'} value={Array.isArray(policy.value) ? policy.value.join(', ') : String(policy.value ?? '')} onChange={(event) => updateRow(index, { value: event.target.value })} />}
          <button className="danger-button" onClick={() => removeRow(index)}>Удалить</button>
        </div>
      ))}
      <div className="form-actions"><button className="primary-button" disabled={saving} onClick={() => void save()}>{saving ? <Spinner /> : 'Сохранить политики'}</button></div>
    </section>
  );
}
