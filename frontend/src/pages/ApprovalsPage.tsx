import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bookmark,
  Check,
  CheckSquare,
  FileText,
  MapPin,
  X,
} from 'lucide-react';
import { CompanyAvatar } from '../components/CompanyAvatar';
import { EmptyState } from '../components/EmptyState';
import { CardSkeleton } from '../components/LoadingSkeleton';
import {
  ApplicationStatusBadge,
  ApprovalStatusBadge,
  MatchBadge,
  SourceBadge,
} from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useSavedJobs } from '../hooks/useSavedJobs';
import {
  ApiError,
  fetchApplications,
  fetchApprovals,
  fetchMatchedJobs,
  recordApproval,
} from '../services/api';
import type {
  ApplicationRecord,
  Approval,
  ApprovalStatus,
  JobMatch,
} from '../types/api';
import { cleanJobTitle, formatDate } from '../utils/format';

export function ApprovalsPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const { isSaved, toggleSaved } = useSavedJobs(user?.id);

  const [tab, setTab] = useState<'pending' | 'history'>('pending');
  const [matches, setMatches] = useState<JobMatch[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [appByJobId, setAppByJobId] = useState<Record<string, ApplicationRecord>>({});
  const [loading, setLoading] = useState(true);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [busyStage, setBusyStage] = useState<'Approving' | 'Preparing' | null>(null);
  const [lastOutcome, setLastOutcome] = useState<{
    title: string;
    stage: string;
    reason: string;
  } | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [matchRes, approvalRes, appsRes] = await Promise.all([
        fetchMatchedJobs({ limit: 50 }),
        fetchApprovals(),
        fetchApplications(),
      ]);
      setMatches(matchRes.items);
      setApprovals(approvalRes.items);
      const map: Record<string, ApplicationRecord> = {};
      for (const app of appsRes.items) map[app.job_id] = app;
      setAppByJobId(map);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Unable to load approval queue.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const approvedOrRejectedIds = useMemo(
    () => new Set(approvals.map((a) => a.job_id)),
    [approvals],
  );

  const pendingMatches = useMemo(
    () => matches.filter((m) => !approvedOrRejectedIds.has(m.job_id)),
    [matches, approvedOrRejectedIds],
  );

  const handleDecision = async (jobId: string, title: string, decision: ApprovalStatus) => {
    setBusyJobId(jobId);
    setBusyStage(decision === 'approved' ? 'Approving' : null);
    try {
      // Backend automatically prepares materials and evaluates automation safety checks on approval.
      const created = await recordApproval(jobId, decision, {
        auto_prepare: decision === 'approved',
      });
      setApprovals((prev) => [created, ...prev]);

      if (decision === 'approved') {
        setBusyStage('Preparing');
        if (created.application) {
          setAppByJobId((prev) => ({
            ...prev,
            [jobId]: created.application as ApplicationRecord,
          }));
        }
        const stage = created.workflow?.stage || created.application?.status || 'Prepared';
        const reason =
          created.workflow?.reason || 'Application materials prepared automatically.';
        setLastOutcome({ title, stage, reason });
        showToast(`${stage}: ${reason}`, stage === 'Needs User Action' ? 'info' : 'success');
      } else {
        showToast('Job rejected and moved to history.', 'info');
      }
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Action failed.', 'error');
    } finally {
      setBusyJobId(null);
      setBusyStage(null);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink">
            Approval Centre
          </h1>
          <p className="mt-1 text-sm text-muted">
            One approval automatically prepares your tailored application and safely checks
            automation eligibility.
          </p>
        </div>

        <div className="inline-flex rounded-[12px] border border-line bg-surface p-1">
          <button
            type="button"
            onClick={() => setTab('pending')}
            className={`rounded-[9px] px-3.5 py-1.5 text-xs font-medium transition-colors ${
              tab === 'pending' ? 'bg-primary text-white' : 'text-muted hover:text-ink'
            }`}
          >
            Awaiting approval ({pendingMatches.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('history')}
            className={`rounded-[9px] px-3.5 py-1.5 text-xs font-medium transition-colors ${
              tab === 'history' ? 'bg-primary text-white' : 'text-muted hover:text-ink'
            }`}
          >
            History ({approvals.length})
          </button>
        </div>
      </div>

      {/* Live automatic preparation outcome banner */}
      {lastOutcome && (
        <div
          className={`card flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center ${
            lastOutcome.stage === 'Needs User Action'
              ? 'border-warning/30 bg-warning-soft'
              : 'border-success/25 bg-success-soft'
          }`}
        >
          <div>
            <p className="text-sm font-medium text-ink">
              {lastOutcome.title} — {lastOutcome.stage}
            </p>
            <p className="mt-0.5 text-xs text-ink/80">{lastOutcome.reason}</p>
          </div>
          <Link to="/applications" className="btn-primary shrink-0 py-2 text-xs">
            <FileText className="h-3.5 w-3.5" />
            View application
          </Link>
        </div>
      )}

      {error && (
        <div className="card border-danger/20 bg-danger-soft p-5 text-sm text-danger">{error}</div>
      )}

      {loading ? (
        <CardSkeleton count={2} />
      ) : tab === 'pending' ? (
        pendingMatches.length === 0 ? (
          <EmptyState
            icon={CheckSquare}
            title="You are all caught up"
            description="Every discovered match has been reviewed. Sync new jobs or check your approval history."
            action={
              <Link to="/jobs" className="btn-secondary">
                Browse jobs
              </Link>
            }
          />
        ) : (
          <div className="space-y-4">
            {pendingMatches.map((match) => {
              const title = cleanJobTitle(match.job.title);
              const busy = busyJobId === match.job_id;
              const saved = isSaved(match.job_id);
              return (
                <article key={match.job_id} className="card p-5 sm:p-6">
                  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                    <div className="flex items-start gap-3.5">
                      <CompanyAvatar company={match.job.company} />
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-medium text-muted">
                            {match.job.company}
                          </span>
                          <SourceBadge isDemo={match.job.is_demo} source={match.job.source} />
                        </div>
                        <h2 className="mt-0.5 text-lg font-medium tracking-[-0.01em] text-ink">
                          {title}
                        </h2>
                        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3.5 w-3.5" />
                            {match.job.location}
                          </span>
                          <span>{match.job.employment_type}</span>
                        </div>
                      </div>
                    </div>
                    <div className="shrink-0 self-start">
                      <MatchBadge score={match.match_score} />
                    </div>
                  </div>

                  <p className="mt-4 text-sm leading-relaxed text-ink/85">{match.explanation}</p>

                  <div className="mt-4 flex flex-wrap gap-1.5">
                    {match.matched_skills.map((skill) => (
                      <span
                        key={skill}
                        className="rounded-full bg-success-soft px-2.5 py-0.5 text-[11px] font-medium text-success"
                      >
                        {skill}
                      </span>
                    ))}
                    {match.missing_skills.slice(0, 4).map((skill) => (
                      <span
                        key={skill}
                        className="rounded-full bg-warning-soft px-2.5 py-0.5 text-[11px] font-medium text-warning"
                      >
                        Missing: {skill}
                      </span>
                    ))}
                  </div>

                  <div className="mt-5 grid gap-2.5 border-t border-line pt-4 sm:flex sm:items-center sm:justify-between">
                    <div className="flex items-center gap-2">
                      <Link
                        to={`/jobs/${match.job_id}`}
                        className="btn-ghost justify-center px-3 py-2 text-xs text-ink sm:justify-start"
                      >
                        View details
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                      <button
                        type="button"
                        onClick={() => {
                          const added = toggleSaved(match.job_id);
                          showToast(
                            added ? 'Saved to your bookmarks.' : 'Removed from bookmarks.',
                            'info',
                          );
                        }}
                        className="btn-ghost px-2.5 py-2 text-xs text-ink"
                        aria-label={saved ? 'Remove bookmark' : 'Save job'}
                      >
                        <Bookmark className="h-3.5 w-3.5" fill={saved ? 'currentColor' : 'none'} />
                        {saved ? 'Saved' : 'Save'}
                      </button>
                    </div>
                    <div className="grid grid-cols-2 gap-2.5 sm:flex">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleDecision(match.job_id, title, 'rejected')}
                        className="btn-secondary py-2.5 text-danger hover:bg-danger-soft"
                      >
                        <X className="h-4 w-4" />
                        Reject
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleDecision(match.job_id, title, 'approved')}
                        className="btn-primary py-2.5"
                      >
                        <Check className="h-4 w-4" />
                        {busy && busyStage ? `${busyStage}...` : 'Approve'}
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )
      ) : approvals.length === 0 ? (
        <EmptyState
          icon={CheckSquare}
          title="No decisions recorded yet"
          description="Approve or reject matches from the Awaiting Approval tab to build your history."
        />
      ) : (
        <div className="space-y-3">
          {approvals.map((item) => {
            const jobTitle = cleanJobTitle(item.job?.title || 'Job listing');
            const app = appByJobId[item.job_id];
            return (
              <div
                key={item.id}
                className="card flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center sm:p-5"
              >
                <div className="flex min-w-0 items-center gap-3.5">
                  <CompanyAvatar company={item.job?.company || 'AF'} size="sm" />
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/jobs/${item.job_id}`}
                        className="truncate text-sm font-medium text-ink hover:underline"
                      >
                        {jobTitle}
                      </Link>
                      <ApprovalStatusBadge status={item.status} />
                      {app && <ApplicationStatusBadge status={app.status} />}
                    </div>
                    <p className="mt-0.5 text-xs text-muted">
                      {item.job?.company || 'Employer'} · {item.job?.location || '—'} ·{' '}
                      {formatDate(item.updated_at)}
                    </p>
                    {app?.status === 'Needs User Action' && app.last_error && (
                      <p className="mt-1 text-[11px] text-warning">{app.last_error}</p>
                    )}
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {app && (
                    <Link to="/applications" className="btn-secondary py-2 text-xs">
                      <FileText className="h-3.5 w-3.5" />
                      View application
                    </Link>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
