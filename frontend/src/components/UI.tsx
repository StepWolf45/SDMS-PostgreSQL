import type { ReactNode } from 'react';

export function StatusBadge({ status }: { status: string }) {
  const labels: Record<string, string> = {
    REGISTERED: 'Зарегистрирована',
    SCANNING: 'Сканирование',
    SCANNED: 'Проанализирована',
    CONFIGURED: 'Настроена',
    PUBLISHED: 'Опубликована',
    ERROR: 'Ошибка',
    CONFIRMED: 'Подтверждено',
    UNREVIEWED: 'Требует проверки',
    NOT_SENSITIVE: 'Не чувствительный',
    SUCCESS: 'Успешно',
    FAILURE: 'Отказ',
  };
  return <span className={`status status-${status.toLowerCase()}`}>{labels[status] ?? status}</span>;
}

export function Notice({ type, children }: { type: 'error' | 'success' | 'info'; children: ReactNode }) {
  return <div className={`notice notice-${type}`}>{children}</div>;
}

export function EmptyState({ title, text }: { title: string; text: string }) {
  return (
    <div className="empty-state">
      <div className="empty-mark">SD</div>
      <h3>{title}</h3>
      <p>{text}</p>
    </div>
  );
}

export function Spinner() {
  return <span className="spinner" aria-label="Загрузка" />;
}
