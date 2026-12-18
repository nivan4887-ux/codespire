import type {
  ApplicationMethod,
  ApplicationStatus,
  ApprovalStatus,
  PriorityTier,
} from '../types/api';
import { getMatchTone } from '../utils/format';

export function ApplicationMethodBadge({ method }: { method?: ApplicationMethod }) {
  if (!method) return null;
  const meta: Record<ApplicationMethod, { label: string; style: string }> = {
    DIRECT_FORM: { label: 'Direct Application', style: 'border-accent/25 bg-accent-soft text-accent' },
    GOOGLE_FORM: { label: 'Google Form', style: 'border-accent/25 bg-accent-soft text-accent' },
    EMAIL: { label: 'Email Required', style: 'border-success/25 bg-success-soft text-success' },
    FORM_THEN_EMAIL: { label: 'Form + Email', style: 'border-warning/30 bg-warning-soft text-warning' },
    MANUAL: { label: 'Manual Application Required', style: 'border-line bg-subtle text-ink' },
    UNKNOWN: { label: 'Method Unknown', style: 'border-line bg-subtle text-muted' },
  };
  const item = meta[method] || meta.UNKNOWN;
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${item.style}`}>
      {item.label}
    </span>
  );
}

export function MatchBadge({ score }: { score: number }) {
  const tone = getMatchTone(score);
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium tabular ${tone.bg} ${tone.text} ${tone.ring}`}
    >
      {Math.round(score)}% match
    </span>
  );
}

export function PriorityBadge({ tier }: { tier?: PriorityTier }) {
  if (!tier) return null;
  const styles: Record<PriorityTier, string> = {
    'High Priority': 'border-success/25 bg-success-soft text-success',
    'Good Match': 'border-accent/25 bg-accent-soft text-accent',
    'Low Match': 'border-line bg-subtle text-muted',
  };
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${styles[tier]}`}>
      {tier}
    </span>
  );
}

export function SourceBadge({ isDemo, source }: { isDemo: boolean; source: string }) {
  if (isDemo || source.toLowerCase() === 'demo') {
    return (
      <span className="inline-flex items-center rounded-full border border-warning/25 bg-warning-soft px-2 py-0.5 text-[11px] font-medium text-warning">
        Demo listing
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-full border border-line bg-subtle px-2 py-0.5 text-[11px] font-medium capitalize text-muted">
      {source}
    </span>
  );
}

export function ApprovalStatusBadge({ status }: { status: ApprovalStatus }) {
  if (status === 'approved') {
    return (
      <span className="inline-flex items-center rounded-full border border-success/20 bg-success-soft px-2.5 py-0.5 text-xs font-medium text-success">
        Approved
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-full border border-danger/20 bg-danger-soft px-2.5 py-0.5 text-xs font-medium text-danger">
      Rejected
    </span>
  );
}

export function ApplicationStatusBadge({ status }: { status: ApplicationStatus }) {
  const styles: Record<ApplicationStatus, string> = {
    Discovered: 'border-line bg-subtle text-muted',
    Recommended: 'border-accent/20 bg-accent-soft text-accent',
    Approved: 'border-success/20 bg-success-soft text-success',
    Preparing: 'border-accent/25 bg-accent-soft text-accent',
    Prepared: 'border-line bg-subtle text-ink',
    'Ready for Automation': 'border-accent/25 bg-accent-soft text-accent',
    'Ready for Review': 'border-accent/20 bg-accent-soft text-accent',
    Running: 'border-accent/30 bg-accent-soft text-accent',
    'Needs User Action': 'border-warning/30 bg-warning-soft text-warning',
    Submitted: 'border-success/25 bg-success-soft text-success',
    Interview: 'border-success/25 bg-success-soft text-success',
    Rejected: 'border-danger/20 bg-danger-soft text-danger',
    Withdrawn: 'border-line bg-subtle text-muted',
    Failed: 'border-danger/25 bg-danger-soft text-danger',
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[status] || styles.Prepared}`}
    >
      {status}
    </span>
  );
}
