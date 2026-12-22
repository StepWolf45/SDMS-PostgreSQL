import { expect, request, test } from '@playwright/test';

const baseURL = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8000';

async function ensureOk(response: { ok(): boolean; status(): number; text(): Promise<string> }) {
  if (!response.ok()) throw new Error(`${response.status()}: ${await response.text()}`);
}

test.beforeAll(async () => {
  const api = await request.newContext({ baseURL });
  const login = await api.post('/api/auth/login', { data: { username: 'admin', password: 'Admin123!' } });
  await ensureOk(login);
  const auth = await login.json();
  const headers = { 'X-CSRF-Token': auth.csrf_token };
  const tablesResponse = await api.get('/api/catalog/tables');
  await ensureOk(tablesResponse);
  const tables = await tablesResponse.json();
  let current = tables.find((item: { table: { table_name: string } }) => item.table.table_name === 'patients');
  if (current?.table.status === 'PUBLISHED') {
    await api.dispose();
    return;
  }

  let tableId = current?.table.id;
  if (!tableId) {
    const registered = await api.post('/api/catalog/tables', {
      headers,
      data: { schema_name: 'demo', table_name: 'patients', display_name: 'Пациенты' },
    });
    await ensureOk(registered);
    tableId = (await registered.json()).id;
  }
  const scan = await api.post(`/api/catalog/tables/${tableId}/scan`, { headers });
  await ensureOk(scan);
  const detailResponse = await api.get(`/api/catalog/tables/${tableId}`);
  await ensureOk(detailResponse);
  const detail = await detailResponse.json();
  const decisions = detail.columns.map((column: { id: number; column_name: string; sensitivity_code: string | null; sensitivity_level: number }) => {
    const sensitive = column.column_name !== 'department' && Boolean(column.sensitivity_code);
    return {
      column_id: column.id,
      classification_status: sensitive ? 'CONFIRMED' : 'NOT_SENSITIVE',
      sensitivity_code: sensitive ? column.sensitivity_code : null,
      sensitivity_level: sensitive ? column.sensitivity_level : 0,
    };
  });
  const review = await api.post(`/api/catalog/tables/${tableId}/review`, { headers, data: { decisions } });
  await ensureOk(review);
  const usersResponse = await api.get('/api/admin/users');
  await ensureOk(usersResponse);
  const users = (await usersResponse.json()).items;
  const operator = users.find((user: { username: string }) => user.username === 'operator');
  const analyst = users.find((user: { username: string }) => user.username === 'analyst');
  const columns = Object.fromEntries(detail.columns.map((column: { column_name: string }) => [column.column_name, column]));
  const columnPolicies = [
    { column: 'full_name', role_id: operator.data_role_id, user_id: null, access_mode: 'MASK', mask_function: 'PARTIAL', mask_params: { keep_start: 1, keep_end: 0 } },
    { column: 'email', role_id: operator.data_role_id, user_id: null, access_mode: 'MASK', mask_function: 'EMAIL', mask_params: {} },
    { column: 'email', role_id: null, user_id: operator.id, access_mode: 'ORIGINAL', mask_function: null, mask_params: {} },
    { column: 'card_number', role_id: operator.data_role_id, user_id: null, access_mode: 'MASK', mask_function: 'CARD', mask_params: {} },
    { column: 'diagnosis', role_id: operator.data_role_id, user_id: null, access_mode: 'HIDE', mask_function: null, mask_params: {} },
    { column: 'full_name', role_id: analyst.data_role_id, user_id: null, access_mode: 'HIDE', mask_function: null, mask_params: {} },
    { column: 'full_name', role_id: null, user_id: analyst.id, access_mode: 'MASK', mask_function: 'PSEUDONYM', mask_params: {} },
    { column: 'diagnosis', role_id: analyst.data_role_id, user_id: null, access_mode: 'ORIGINAL', mask_function: null, mask_params: {} },
  ].map((policy) => ({ ...policy, column_id: columns[policy.column].id, column: undefined }));
  const saved = await api.put(`/api/policies/tables/${tableId}`, {
    headers,
    data: {
      table_access: [
        { role_id: operator.data_role_id, user_id: null, allowed: true },
        { role_id: analyst.data_role_id, user_id: null, allowed: true },
      ],
      column_policies: columnPolicies,
      row_policies: [
        { column_id: columns.department.id, role_id: operator.data_role_id, user_id: null, operator: 'EQ', value: 'Терапия' },
        { column_id: null, role_id: analyst.data_role_id, user_id: null, operator: 'ALL', value: null },
        { column_id: columns.department.id, role_id: null, user_id: analyst.id, operator: 'EQ', value: 'Кардиология' },
      ],
    },
  });
  await ensureOk(saved);
  const published = await api.post(`/api/policies/tables/${tableId}/publish`, { headers });
  await ensureOk(published);
  await api.dispose();
});

async function signIn(page: import('@playwright/test').Page, username: string, password: string) {
  await page.goto('/');
  await page.getByLabel('Логин').fill(username);
  await page.getByLabel('Пароль').fill(password);
  await page.getByRole('button', { name: 'Войти', exact: true }).click();
}

test('administrator preview and role-specific user views', async ({ page }, testInfo) => {
  await signIn(page, 'admin', 'Admin123!');
  await expect(page.getByRole('heading', { name: 'Таблицы и политики' })).toBeVisible();
  await expect(page.locator('.table-list-item').filter({ hasText: 'Пациенты' })).toBeVisible();
  await page.locator('.config-tabs').getByRole('button', { name: '3. Публикация' }).click();
  await page.locator('.preview-controls select').selectOption({ label: 'Оператор демонстрационного контура · Оператор' });
  await page.getByRole('button', { name: 'Показать результат' }).click();
  await expect(page.locator('.data-grid tbody')).toContainText('ivanov@example.test');
  await expect(page.locator('.data-grid tbody')).toContainText('**** **** **** 1111');
  await expect(page.locator('.pagination')).toContainText('4');
  await page.screenshot({ path: testInfo.outputPath('admin-preview.png'), fullPage: true });
  await page.locator('.config-tabs').getByRole('button', { name: 'Аудит', exact: true }).click();
  await expect(page.locator('.embedded-audit')).toContainText('Чтение данных');

  await page.getByRole('button', { name: 'Выйти из системы' }).click();
  await signIn(page, 'operator', 'Demo123!');
  await expect(page.getByRole('heading', { name: 'Доступные таблицы' })).toBeVisible();
  await expect(page.locator('.data-grid tbody')).toContainText('ivanov@example.test');
  await expect(page.locator('.data-grid tbody')).toContainText('**** **** **** 1111');
  await expect(page.locator('.data-grid tbody')).not.toContainText('4111111111111111');
  await expect(page.locator('.pagination')).toContainText('4');
  await page.screenshot({ path: testInfo.outputPath('operator-data.png'), fullPage: true });

  await page.getByRole('button', { name: 'Выйти из системы' }).click();
  await signIn(page, 'analyst', 'Demo123!');
  await expect(page.locator('.data-grid tbody')).toContainText('ref_');
  await expect(page.locator('.data-grid tbody')).toContainText('Артериальная гипертензия');
  await expect(page.locator('.pagination')).toContainText('2');
});
