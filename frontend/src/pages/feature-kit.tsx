import { useEffect, useRef, useState, type ReactNode } from 'react';
import { AlertCircle, CheckCircle2, ChevronDown, Inbox, LoaderCircle, X } from 'lucide-react';
import { useInvalidate } from '../lib/api';

export function FeatureHeader({
  title,
  description,
  kicker,
  actions,
}: {
  title: string;
  description: string;
  kicker?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="feature-header">
      <div>
        {kicker && <p className="feature-kicker">{kicker}</p>}
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {actions && <div className="feature-header-actions">{actions}</div>}
    </header>
  );
}

export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`feature-panel ${className}`}>{children}</section>;
}

export function PanelHeading({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="feature-panel-heading">
      <div>
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function Field({
  label,
  children,
  className = '',
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`feature-field ${className}`}>
      <span>{label}</span>
      {children}
    </label>
  );
}

export function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <Field label={label}>
      <span className="feature-select">
        <select value={value} onChange={(event) => onChange(event.target.value)}>
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown size={15} aria-hidden="true" />
      </span>
    </Field>
  );
}

export function Tag({
  children,
  tone = 'neutral',
}: {
  children: ReactNode;
  tone?: 'neutral' | 'success' | 'warning' | 'error' | 'info';
}) {
  return <span className={`feature-tag tone-${tone}`}>{children}</span>;
}

export function Action({
  children,
  onClick,
  secondary = false,
  danger = false,
  disabled = false,
  type = 'button',
  iconOnly = false,
  label,
}: {
  children: ReactNode;
  onClick?: () => void;
  secondary?: boolean;
  danger?: boolean;
  disabled?: boolean;
  type?: 'button' | 'submit';
  iconOnly?: boolean;
  label?: string;
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      title={label}
      aria-label={label}
      className={`feature-button ${secondary ? 'feature-secondary' : ''} ${danger ? 'feature-danger' : ''} ${iconOnly ? 'feature-icon-button' : ''}`}
    >
      {children}
    </button>
  );
}

export function Feedback({
  children,
  tone = 'error',
}: {
  children?: ReactNode;
  tone?: 'error' | 'success' | 'info';
}) {
  if (!children) return null;
  const Icon = tone === 'success' ? CheckCircle2 : AlertCircle;
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={`feature-feedback tone-${tone}`}>
      <Icon size={17} /> <span>{children}</span>
    </div>
  );
}

export function Blank({
  title,
  description,
  icon,
  action,
}: {
  title: string;
  description?: string;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="feature-blank">
      <div className="feature-blank-icon">{icon ?? <Inbox size={24} />}</div>
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function QueryState({
  loading,
  error,
  children,
}: {
  loading?: boolean;
  error?: unknown;
  children?: ReactNode;
}) {
  if (loading)
    return (
      <div className="feature-loading" role="status">
        <LoaderCircle size={20} /> Loading…
      </div>
    );
  if (error) return <Feedback>{errorText(error)}</Feedback>;
  return children;
}

export function Modal({
  title,
  description,
  children,
  onClose,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const section = useRef<HTMLElement>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    const originalFocus = document.activeElement;
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    section.current?.focus();
    function trap(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeRef.current();
      }
      if (event.key !== 'Tab' || !section.current) return;
      const controls = Array.from(
        section.current.querySelectorAll<HTMLElement>(
          'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href], summary, [tabindex="0"]',
        ),
      ).filter((element) => element.getClientRects().length > 0);
      const first = controls[0];
      const last = controls.at(-1);
      if (!first || !last) return;
      if (
        event.shiftKey &&
        (document.activeElement === first || document.activeElement === section.current)
      ) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    window.addEventListener('keydown', trap);
    return () => {
      document.body.style.overflow = originalOverflow;
      window.removeEventListener('keydown', trap);
      if (originalFocus instanceof HTMLElement && originalFocus.isConnected) originalFocus.focus();
    };
  }, []);

  return (
    <div className="feature-modal-scrim" onClick={onClose}>
      <section
        ref={section}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="feature-modal"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="feature-modal-head">
          <div>
            <h2>{title}</h2>
            {description && <p>{description}</p>}
          </div>
          <Action secondary iconOnly label="Close dialog" onClick={onClose}>
            <X size={19} />
          </Action>
        </div>
        {children}
      </section>
    </div>
  );
}

export function useAction() {
  const invalidate = useInvalidate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  async function run<T>(
    request: () => Promise<T>,
    message = '',
    refresh = true,
  ): Promise<T | undefined> {
    setPending(true);
    setError('');
    setSuccess('');
    try {
      const result = await request();
      if (refresh) await invalidate();
      setSuccess(message);
      return result;
    } catch (problem) {
      setError(errorText(problem));
    } finally {
      setPending(false);
    }
  }
  return { pending, error, success, run };
}

export function ActionFeedback({
  action,
}: {
  action: Pick<ReturnType<typeof useAction>, 'error' | 'success'>;
}) {
  return (
    <>
      {action.error && <Feedback>{action.error}</Feedback>}
      {action.success && <Feedback tone="success">{action.success}</Feedback>}
    </>
  );
}

export function errorText(error: unknown) {
  return error instanceof Error
    ? error.message
    : String(error || 'Something went wrong. Please try again.');
}

export function quantity(value: number) {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);
}

const imperialDisplay: Record<string, { factor: number; unit: string }> = {
  g: { factor: 0.03527396, unit: 'oz' },
  kg: { factor: 2.20462262, unit: 'lb' },
  ml: { factor: 0.03381402, unit: 'US fl oz' },
  l: { factor: 33.81402, unit: 'US fl oz' },
};

export function displayQuantity(value: number, unit: string, preference?: string) {
  const conversion = preference === 'imperial' ? imperialDisplay[unit.toLowerCase()] : undefined;
  return conversion
    ? `${quantity(value * conversion.factor)} ${conversion.unit}`
    : `${quantity(value)} ${unit}`;
}

export function calendarDate(value?: string | null) {
  if (!value) return '—';
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return Number.isNaN(date.valueOf())
    ? value
    : new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' }).format(
        date,
      );
}

export function currency(value: number, code = 'INR') {
  return new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency: code,
    maximumFractionDigits: 2,
  }).format(value);
}

export function titleCase(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}
