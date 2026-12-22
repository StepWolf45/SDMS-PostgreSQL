import type { RowsResponse } from '../types';
import { EmptyState, Spinner } from './UI';

interface DataGridProps {
  columns: string[];
  data: RowsResponse | null;
  loading?: boolean;
  onPage: (page: number) => void;
}

function CellValue({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="null-value">скрыто</span>;
  if (typeof value === 'boolean') return <>{value ? 'да' : 'нет'}</>;
  if (typeof value === 'object') return <>{JSON.stringify(value)}</>;
  const text = String(value);
  return <span className={text.includes('*') ? 'masked-value' : ''}>{text}</span>;
}

export default function DataGrid({ columns, data, loading, onPage }: DataGridProps) {
  const rows = data?.items ?? [];
  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / (data?.page_size ?? 25)));
  return (
    <div className="data-grid-wrap">
      {loading && <div className="grid-loading"><Spinner /></div>}
      {!loading && rows.length === 0 ? (
        <EmptyState title="Нет строк для отображения" text="Проверьте политики доступа и фильтры строк" />
      ) : (
        <div className="table-scroll">
          <table className="data-grid">
            <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
            <tbody>{rows.map((row, rowIndex) => (
              <tr key={rowIndex}>{columns.map((column) => <td key={column}><CellValue value={row[column]} /></td>)}</tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {data && data.total > 0 && (
        <div className="pagination">
          <span>Всего: <strong>{data.total}</strong> · Страница {data.page} из {totalPages}</span>
          <div><button className="secondary-button" disabled={data.page <= 1 || loading} onClick={() => onPage(data.page - 1)}>Назад</button><button className="secondary-button" disabled={data.page >= totalPages || loading} onClick={() => onPage(data.page + 1)}>Далее</button></div>
        </div>
      )}
    </div>
  );
}
