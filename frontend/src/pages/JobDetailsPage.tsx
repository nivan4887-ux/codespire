import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  Bookmark,
  Briefcase,
  Check,
  Clock,
  ExternalLink,
  FileText,
  MapPin,
  X,
} from 'lucide-react';
import { CompanyAvatar } from '../components/CompanyAvatar';
import { PageLoader } from '../components/LoadingSkeleton';
import { MatchScoreRing } from '../components/MatchScoreRing';
import {
  ApplicationMethodBadge,
  ApplicationStatusBadge,
  ApprovalStatusBadge,
  SourceBadge,
} from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useSavedJobs } from '../hooks/useSavedJobs';
import {
  ApiError,
  fetchApplications,
  fetchApprovals,
  fetchJobById,
  fetchMatchedJobs,
  recordApproval,
} from '../services/api';
import type { ApplicationRecord, ApprovalStatus, Job, JobMatch } from '../types/api';
import { cleanJobTitle, formatDate, getMatchTone } from '../utils/format';

export function JobDetailsPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { showToast } = useToast();
  const { isSaved, toggleSaved } = useSavedJobs(user?.id);

  const [job, setJob] = useState<Job | null>(null);
  const [match, setMatch] = useState<JobMatch | null>(null);
  const [approval, setApproval] = useState<ApprovalStatus | null>(null);
  const [application, setApplication] = useState<ApplicationRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [workflowNote, setWorkflowNote] = useState<string | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!jobId) return;
    setLoading(true);
    setError('');
    try {
      const [jobRes, matchedRes, approvalsRes, appsRes] = await Promise.all([
        fetchJobById(jobId),
        fetchMatchedJobs({ limit: 100 }).catch(() => ({ items: [], total: 0 })),
        fetchApprovals().catch(() => ({ items: [], total: 0 })),
        fetchApplications().catch(() => ({ items: [], total: 0 })),
      ]);
      setJob(jobRes);
      setMatch(matchedRes.items.find((m) => m.job_id === jobId) || null);
      const foundApproval = approvalsRes.items.find((a) => a.job_id === jobId);
      setApproval(foundApproval ? foundApproval.status : null);
      const foundApp = appsRes.items.find((a) => a.job_id === jobId);
      setApplication(foundApp || null);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Unable to load job details.');
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDecision = async (decision: ApprovalStatus) => {
    if (!job) return;
    setActionBusy(true);
    setWorkflowNote(decision === 'approved' ? 'Approving and preparing tailored application...' : null);
    try {
      const saved = await recordApproval(job.id, decision, {
        auto_prepare: decision === 'approved',
      });
      setApproval(saved.status);
      if (saved.application) {
        setApplication(saved.application as ApplicationRecord);
      }
      const note =
        decision === 'approved'
          ? saved.workflow?.reason || 'Application materials prepared automatically.'
          : 'Job rejected. No application will be prepared.';
      setWorkflowNote(note);
      showToast(
        decision === 'approved'
          ? `${saved.workflow?.stage || 'Prepared'}: ${note}`
          : note,
        decision === 'approved' && saved.workflow?.stage !== 'Needs User Action'
          ? 'success'
          : 'info',
      );
    } catch (err) {
      setWorkflowNote(null);
      showToast(err instanceof ApiError ? err.detail : 'Could not save decision.', 'error');
    } finally {
      setActionBusy(false);
    }
  };

  if (loading) return <PageLoader />;

  if (error || !job) {
    return (
      <div className="space-y-4">
        <Link to="/jobs" className="btn-ghost -ml-2 inline-flex">
          <ArrowLeft className="h-4 w-4" />
          Back to jobs
        </Link>
        <div className="card border-danger/20 bg-danger-soft p-6 text-sm text-danger">
          {error || 'Job listing not found.'}
        </div>
      </div>
    );
  }

  const title = cleanJobTitle(job.title);
  const breakdownEntries = Object.entries(match?.score_breakdown || {});
  const maxByFactor: Record<string, number> = {
    skills: 50,
    experience: 20,
    role_alignment: 15,
    location: 6,
    employment_type: 4,
    education: 5,
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <button type="button" onClick={() => navigate(-1)} className="btn-ghost -ml-2">
          <ArrowLeft className="h-4 w-4" />
          Back
        </button>
        {job.job_url && !job.is_demo && (
          <a
            href={job.job_url}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-secondary py-2 text-xs"
          >
            Original posting
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>

      {/* Main Split Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Job Information */}
        <div className="space-y-5 lg:col-span-8">
          <div className="card p-6 sm:p-7">
            <div className="flex flex-wrap items-start gap-4">
              <CompanyAvatar company={job.company} size="lg" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-muted">{job.company}</span>
                  <SourceBadge isDemo={job.is_demo} source={job.source} />
                  <ApplicationMethodBadge method={job.application_method} />
                  {approval && <ApprovalStatusBadge status={approval} />}
                </div>
                <h1 className="mt-1 text-2xl font-light tracking-[-0.02em] text-ink sm:text-[28px]">
                  {title}
                </h1>
                <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted">
                  <span className="inline-flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5" />
                    {job.location}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Briefcase className="h-3.5 w-3.5" />
                    {job.employment_type}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5" />
                    Posted {formatDate(job.posted_at)}
                  </span>
                </div>
              </div>
            </div>

            {job.is_demo && (
              <div className="mt-5 rounded-[12px] border border-warning/25 bg-warning-soft px-4 py-3 text-xs text-warning">
                This is a sample demonstration listing seeded because no external Greenhouse board
                is configured. Do not treat it as a live employer opening.
              </div>
            )}

            <div className="mt-6 border-t border-line pt-6">
              <h2 className="text-[15px] font-medium text-ink">Role description</h2>
              <p className="mt-2.5 whitespace-pre-line text-sm leading-relaxed text-ink/85">
                {job.description}
              </p>
            </div>

            {job.requirements.length > 0 && (
              <div className="mt-6 border-t border-line pt-6">
                <h2 className="text-[15px] font-medium text-ink">Listed requirements</h2>
                <ul className="mt-3 space-y-2">
                  {job.requirements.map((req, idx) => (
                    <li key={idx} className="flex items-start gap-2.5 text-sm text-ink/85">
                      <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-muted" />
                      <span>{req}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Match Explanation & Skills Breakdown */}
          {match && (
            <div className="card p-6 sm:p-7">
              <h2 className="text-[16px] font-medium text-ink">Why this matches your profile</h2>
              <p className="mt-2 text-sm leading-relaxed text-ink/85">{match.explanation}</p>
              <p className="mt-2 text-xs text-muted">
                Experience assessment: {match.experience_compatibility} · Mode:{' '}
                {match.matching_mode === 'deterministic' ? 'Deterministic scoring' : 'AI-assisted'}
              </p>

              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <div className="rounded-[12px] border border-line bg-subtle/60 p-4">
                  <p className="text-xs font-medium text-success">
                    Matched skills ({match.matched_skills.length})
                  </p>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {match.matched_skills.length > 0 ? (
                      match.matched_skills.map((s) => (
                        <span
                          key={s}
                          className="rounded-full bg-success-soft px-2.5 py-0.5 text-xs font-medium text-success"
                        >
                          {s}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-muted">No overlapping skills detected yet.</span>
                    )}
                  </div>
                </div>
                <div className="rounded-[12px] border border-line bg-subtle/60 p-4">
                  <p className="text-xs font-medium text-warning">
                    Missing skills ({match.missing_skills.length})
                  </p>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {match.missing_skills.length > 0 ? (
                      match.missing_skills.map((s) => (
                        <span
                          key={s}
                          className="rounded-full bg-warning-soft px-2.5 py-0.5 text-xs font-medium text-warning"
                        >
                          {s}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-muted">No missing required skills detected.</span>
                    )}
                  </div>
                </div>
              </div>

              {match.eligibility_warnings.length > 0 && (
                <div className="mt-4 rounded-[12px] border border-warning/25 bg-warning-soft p-4">
                  <div className="flex items-center gap-2 text-xs font-medium text-warning">
                    <AlertTriangle className="h-4 w-4" />
                    Eligibility notes
                  </div>
                  <ul className="mt-2 space-y-1 text-xs text-ink/80">
                    {match.eligibility_warnings.map((w, idx) => (
                      <li key={idx}>• {w}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right: Match Score & Intentional Actions */}
        <aside className="space-y-4 lg:col-span-4">
          {match && (
            <div className="card p-6">
              <div className="flex items-center gap-4">
                <MatchScoreRing score={match.match_score} />
                <div>
                  <p className="text-xs font-medium text-muted">Match score</p>
                  <p className="mt-0.5 text-base font-medium text-ink">
                    {getMatchTone(match.match_score).label}
                  </p>
                  <p className="text-[11px] text-muted">Scored against your profile & resume</p>
                </div>
              </div>

              {breakdownEntries.length > 0 && (
                <div className="mt-5 space-y-2.5 border-t border-line pt-4">
                  {breakdownEntries.map(([key, value]) => {
                    const max = maxByFactor[key] || 100;
                    const pct = Math.min(100, Math.round((value / max) * 100));
                    const label = key.replace('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase());
                    return (
                      <div key={key}>
                        <div className="flex justify-between text-xs">
                          <span className="text-muted">{label}</span>
                          <span className="font-medium tabular text-ink">
                            {value}/{max}
                          </span>
                        </div>
                        <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                          <div
                            className="h-full rounded-full bg-primary"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* Decision Card */}
          <div className="card p-6">
            <h2 className="text-[15px] font-medium text-ink">Your decision</h2>
            <p className="mt-1 text-xs leading-relaxed text-muted">
              Approving a role unlocks tailored application preparation. Nothing is ever
              automatically submitted.
            </p>

            <div className="mt-5 flex flex-col gap-2.5">
              {application && (
                <div className="flex items-center justify-between rounded-control border border-line bg-subtle px-3 py-2 text-xs">
                  <span className="text-muted">Status</span>
                  <ApplicationStatusBadge status={application.status} />
                </div>
              )}

              {workflowNote && (
                <div className="rounded-control border border-line bg-subtle/80 px-3 py-2 text-xs text-ink/80">
                  {workflowNote}
                </div>
              )}

              {!approval && (
                <>
                  <button
                    type="button"
                    onClick={() => handleDecision('approved')}
                    disabled={actionBusy}
                    className="btn-primary w-full py-2.5"
                  >
                    <Check className="h-4 w-4" />
                    {actionBusy ? 'Approving & preparing...' : 'Approve job'}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDecision('rejected')}
                    disabled={actionBusy}
                    className="btn-secondary w-full py-2.5 text-danger hover:bg-danger-soft"
                  >
                    <X className="h-4 w-4" />
                    Reject job
                  </button>
                </>
              )}

              {application && (
                <Link to="/applications" className="btn-primary w-full py-2.5">
                  <FileText className="h-4 w-4" />
                  View application
                </Link>
              )}

              {approval === 'rejected' && (
                <div className="rounded-control border border-line bg-subtle p-3 text-center text-xs text-muted">
                  You rejected this role. No application materials will be generated.
                </div>
              )}

              <button
                type="button"
                onClick={() => {
                  const added = toggleSaved(job.id);
                  showToast(added ? 'Saved to your bookmarks.' : 'Removed from bookmarks.', 'info');
                }}
                className="btn-secondary w-full py-2.5"
              >
                <Bookmark
                  className="h-4 w-4"
                  fill={isSaved(job.id) ? 'currentColor' : 'none'}
                />
                {isSaved(job.id) ? 'Saved' : 'Save job'}
              </button>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
