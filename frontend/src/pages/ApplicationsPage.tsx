import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  ExternalLink,
  FileText,
  History,
  Mail,
  Play,
  Send,
  X,
} from 'lucide-react';
import { CompanyAvatar } from '../components/CompanyAvatar';
import { EmptyState } from '../components/EmptyState';
import { CardSkeleton } from '../components/LoadingSkeleton';
import {
  ApplicationMethodBadge,
  ApplicationStatusBadge,
  SourceBadge,
} from '../components/StatusBadge';
import { useToast } from '../context/ToastContext';
import {
  ApiError,
  executeApplication,
  fetchApplicationEvents,
  fetchApplications,
  fetchEmailDraft,
  resumeApplication,
  sendEmailApplication,
  updateApplicationStatus,
} from '../services/api';
import {
  APPLICATION_STATUSES,
  type ApplicationRecord,
  type ApplicationStatus,
  type EmailDraft,
  type ExecutionEvent,
} from '../types/api';
import { cleanJobTitle, formatDate, formatRelativeDate } from '../utils/format';

export function ApplicationsPage() {
  const { showToast } = useToast();

  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [selected, setSelected] = useState<ApplicationRecord | null>(null);
  const [activeTab, setActiveTab] = useState<'cover' | 'resume' | 'email' | 'events'>('cover');
  const [events, setEvents] = useState<ExecutionEvent[]>([]);
  const [emailDraft, setEmailDraft] = useState<EmailDraft | null>(null);
  const [emailTo, setEmailTo] = useState('');
  const [emailSubject, setEmailSubject] = useState('');
  const [emailBody, setEmailBody] = useState('');
  const [emailAuthorized, setEmailAuthorized] = useState(false);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchApplications();
      setApplications(res.items);
      setSelected((prev) =>
        prev ? res.items.find((a) => a.id === prev.id) || res.items[0] || null : null,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Unable to load applications.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const loadSelectedDetails = useCallback(async (app: ApplicationRecord) => {
    try {
      const [ev, draft] = await Promise.all([
        fetchApplicationEvents(app.id).catch(() => []),
        fetchEmailDraft(app.id).catch(() => null),
      ]);
      setEvents(ev);
      setEmailDraft(draft);
      if (draft) {
        setEmailTo(draft.to);
        setEmailSubject(draft.subject);
        setEmailBody(draft.body);
      }
    } catch {
      // keep UI responsive
    }
  }, []);

  useEffect(() => {
    if (selected) {
      loadSelectedDetails(selected);
      setAnswers({});
      setEmailAuthorized(false);
      if (
        activeTab === 'email' &&
        selected.application_method !== 'EMAIL' &&
        selected.application_method !== 'FORM_THEN_EMAIL'
      ) {
        setActiveTab('cover');
      }
    }
  }, [selected, loadSelectedDetails, activeTab]);

  const handleStatusChange = async (appId: string, nextStatus: ApplicationStatus) => {
    setBusyId(appId);
    try {
      const updated = await updateApplicationStatus(appId, nextStatus);
      setApplications((prev) => prev.map((a) => (a.id === appId ? updated : a)));
      setSelected((prev) => (prev?.id === appId ? updated : prev));
      await loadSelectedDetails(updated);
      showToast(`Status updated to "${nextStatus}".`, 'success');
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Failed to update status.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleExecute = async (app: ApplicationRecord) => {
    setBusyId(app.id);
    try {
      await executeApplication(app.id);
      showToast('Execution task queued. Worker will pause if user input is needed.', 'success');
      await load();
      await loadSelectedDetails(app);
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Unable to queue execution.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleResume = async (app: ApplicationRecord) => {
    setBusyId(app.id);
    try {
      await resumeApplication(app.id, answers);
      showToast('Answers saved and execution re-queued.', 'success');
      await load();
      await loadSelectedDetails(app);
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Unable to resume execution.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleSendEmail = async (app: ApplicationRecord) => {
    setBusyId(app.id);
    try {
      const res = await sendEmailApplication(app.id, {
        to: emailTo.trim(),
        subject: emailSubject.trim(),
        body: emailBody.trim(),
        authorized: emailAuthorized,
      });
      showToast(`Email sent and verified (ID: ${res.message_id}).`, 'success');
      await load();
      await loadSelectedDetails(app);
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Email send failed.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleCopy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`${label} copied to clipboard.`, 'success');
    } catch {
      showToast('Clipboard copy failed. Select and copy manually.', 'error');
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink">Applications</h1>
          <p className="mt-1 text-sm text-muted">
            Review tailored drafts, inspect execution history, and verify actual submissions.
          </p>
        </div>
        <Link to="/approvals" className="btn-secondary">
          Open Approval Centre
        </Link>
      </div>

      {error && (
        <div className="card border-danger/20 bg-danger-soft p-5 text-sm text-danger">{error}</div>
      )}

      {loading ? (
        <CardSkeleton count={2} />
      ) : applications.length === 0 ? (
        <EmptyState
          icon={Send}
          title="No prepared applications yet"
          description="Approve a job match in the Approval Centre to generate a tailored resume summary and cover letter."
          action={
            <Link to="/approvals" className="btn-primary">
              Review approvals
            </Link>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Application List */}
          <div className={`space-y-3 ${selected ? 'lg:col-span-5' : 'lg:col-span-12'}`}>
            {applications.map((app) => {
              const title = cleanJobTitle(app.job?.title || 'Job listing');
              const isActive = selected?.id === app.id;
              return (
                <article
                  key={app.id}
                  className={`card p-5 transition-all ${
                    isActive ? 'border-ink ring-1 ring-ink/10' : 'hover:border-ink/20'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex min-w-0 items-start gap-3">
                      <CompanyAvatar company={app.job?.company || 'AF'} size="sm" />
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="truncate text-sm font-medium text-ink">{title}</h2>
                          {app.job && (
                            <SourceBadge isDemo={app.job.is_demo} source={app.job.source} />
                          )}
                        </div>
                        <p className="mt-0.5 text-xs text-muted">
                          {app.job?.company || 'Employer'} · {formatDate(app.created_at)}
                        </p>
                      </div>
                    </div>
                    <ApplicationStatusBadge status={app.status} />
                  </div>

                  {app.submission_verified && (
                    <div className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-success-soft px-2.5 py-0.5 text-[11px] font-medium text-success">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Verified submission
                      {app.confirmation_message_id ? ` · Mail ID` : ''}
                    </div>
                  )}

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3.5">
                    <select
                      value={app.status}
                      disabled={busyId === app.id}
                      onChange={(e) =>
                        handleStatusChange(app.id, e.target.value as ApplicationStatus)
                      }
                      aria-label={`Update status for ${title}`}
                      className="rounded-[10px] border border-line bg-subtle px-2.5 py-1.5 text-xs font-medium text-ink focus:border-accent focus:outline-none"
                    >
                      {APPLICATION_STATUSES.map((st) => (
                        <option key={st} value={st}>
                          {st}
                        </option>
                      ))}
                    </select>

                    <button
                      type="button"
                      onClick={() => setSelected(app)}
                      className="btn-primary py-1.5 text-xs"
                    >
                      <FileText className="h-3.5 w-3.5" />
                      Inspect
                    </button>
                  </div>
                </article>
              );
            })}
          </div>

          {/* Detail Viewer */}
          {selected && (
            <div className="card flex flex-col p-6 lg:col-span-7">
              <div className="flex items-start justify-between gap-4 border-b border-line pb-4">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="truncate text-lg font-medium text-ink">
                      {cleanJobTitle(selected.job?.title || 'Application materials')}
                    </h2>
                    <ApplicationMethodBadge method={selected.application_method} />
                    <ApplicationStatusBadge status={selected.status} />
                  </div>
                  <p className="mt-0.5 text-xs text-muted">
                    {selected.job?.company} · Channel: {selected.submission_channel || 'manual'} ·{' '}
                    Drafted via {selected.generation_mode === 'gemini' ? 'Gemini AI' : 'template'}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelected(null)}
                  className="rounded-lg p-1.5 text-muted hover:bg-subtle hover:text-ink"
                  aria-label="Close application preview"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {/* Needs User Action Alert / Resume Form */}
              {selected.status === 'Needs User Action' && (
                <div className="mt-4 rounded-[12px] border border-warning/30 bg-warning-soft p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold text-warning">
                    <AlertTriangle className="h-4 w-4" />
                    Action required to continue
                  </div>
                  <p className="mt-1 text-xs text-ink/85">{selected.last_error}</p>
                  {selected.pending_questions && selected.pending_questions.length > 0 && (
                    <div className="mt-3 space-y-2.5">
                      {selected.pending_questions.map((q) => (
                        <div key={q.key}>
                          <label className="label-text">{q.label}</label>
                          <input
                            className="input-field bg-surface text-xs"
                            placeholder={q.reason}
                            value={answers[q.key] || ''}
                            onChange={(e) =>
                              setAnswers((prev) => ({ ...prev, [q.key]: e.target.value }))
                            }
                          />
                        </div>
                      ))}
                      <button
                        type="button"
                        disabled={busyId === selected.id}
                        onClick={() => handleResume(selected)}
                        className="btn-primary py-2 text-xs"
                      >
                        <Play className="h-3.5 w-3.5" />
                        Save answers & resume
                      </button>
                    </div>
                  )}
                </div>
              )}

              {/* Evidence Banner */}
              {selected.submission_verified && (
                <div className="mt-4 rounded-[12px] border border-success/25 bg-success-soft p-3.5 text-xs text-ink">
                  <p className="font-medium text-success">Verified submission evidence</p>
                  {selected.confirmation_reference && (
                    <p className="mt-1">Reference: {selected.confirmation_reference}</p>
                  )}
                  {selected.confirmation_message_id && (
                    <p className="mt-1">Gmail Message ID: {selected.confirmation_message_id}</p>
                  )}
                  {selected.confirmation_url && (
                    <p className="mt-1 truncate">Confirmation URL: {selected.confirmation_url}</p>
                  )}
                </div>
              )}

              {/* Tabs: show Email draft ONLY when job requires EMAIL or FORM_THEN_EMAIL */}
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <div className="inline-flex flex-wrap rounded-[10px] border border-line bg-subtle p-1">
                  {(
                    [
                      ['cover', 'Cover letter'],
                      ['resume', 'Resume'],
                      ...(selected.application_method === 'EMAIL' ||
                      selected.application_method === 'FORM_THEN_EMAIL'
                        ? ([['email', 'Email draft']] as const)
                        : []),
                      ['events', `History (${events.length})`],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setActiveTab(key)}
                      className={`rounded-[7px] px-3 py-1.5 text-xs font-medium transition-colors ${
                        activeTab === key ? 'bg-surface text-ink shadow-sm' : 'text-muted'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                {selected.job && !selected.job.is_demo && !selected.submission_verified && (
                  <button
                    type="button"
                    disabled={busyId === selected.id}
                    onClick={() => handleExecute(selected)}
                    className="btn-secondary py-1.5 text-xs"
                  >
                    <Play className="h-3.5 w-3.5" />
                    Queue automation
                  </button>
                )}
              </div>

              {/* Tab Content */}
              {(activeTab === 'cover' || activeTab === 'resume') && (
                <>
                  <div className="mt-3 flex items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        handleCopy(
                          activeTab === 'cover' ? selected.cover_letter : selected.tailored_resume,
                          activeTab === 'cover' ? 'Cover letter' : 'Tailored resume',
                        )
                      }
                      className="btn-secondary py-1.5 text-xs"
                    >
                      <Copy className="h-3.5 w-3.5" />
                      Copy
                    </button>
                    {selected.job?.job_url && !selected.job.is_demo && (
                      <a
                        href={selected.job.job_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn-primary py-1.5 text-xs"
                      >
                        Employer portal
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                  <pre className="mt-3 max-h-[420px] overflow-auto whitespace-pre-wrap rounded-[12px] border border-line bg-subtle/60 p-4 font-sans text-[13px] leading-relaxed text-ink">
                    {activeTab === 'cover' ? selected.cover_letter : selected.tailored_resume}
                  </pre>
                </>
              )}

              {activeTab === 'email' && (
                <div className="mt-4 space-y-3">
                  <div className="rounded-[10px] border border-line bg-subtle/60 px-3 py-2 text-[11px] text-muted">
                    <Mail className="mr-1.5 inline h-3.5 w-3.5" />
                    Draft preview only — not sent until you click Send with an authorized Gmail
                    connection.
                    {emailDraft?.attachment_filename && (
                      <span className="ml-1 font-medium text-ink">
                        Attachment: {emailDraft.attachment_filename}
                      </span>
                    )}
                  </div>
                  <div>
                    <label className="label-text">To</label>
                    <input
                      className="input-field text-xs"
                      value={emailTo}
                      onChange={(e) => setEmailTo(e.target.value)}
                      placeholder="hiring@company.com"
                    />
                  </div>
                  <div>
                    <label className="label-text">Subject</label>
                    <input
                      className="input-field text-xs"
                      value={emailSubject}
                      onChange={(e) => setEmailSubject(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="label-text">Body</label>
                    <textarea
                      rows={8}
                      className="input-field resize-none text-xs"
                      value={emailBody}
                      onChange={(e) => setEmailBody(e.target.value)}
                    />
                  </div>
                  {selected.application_method === 'FORM_THEN_EMAIL' &&
                    selected.form_status !== 'completed' && (
                      <div className="rounded-[10px] border border-warning/30 bg-warning-soft px-3 py-2 text-xs text-warning">
                        Complete and verify the required application form before sending this
                        follow-up email.
                      </div>
                    )}
                  <label className="flex items-start gap-2 rounded-[10px] border border-line bg-subtle/60 px-3 py-2 text-xs text-ink">
                    <input
                      type="checkbox"
                      className="mt-0.5"
                      checked={emailAuthorized}
                      onChange={(e) => setEmailAuthorized(e.target.checked)}
                    />
                    <span>
                      I authorize ApplyFlow to send this email and attached resume to{' '}
                      <strong>{emailTo || 'the verified recipient'}</strong> via my connected Gmail
                      account.
                    </span>
                  </label>
                  <div className="flex justify-end">
                    <button
                      type="button"
                      disabled={
                        busyId === selected.id ||
                        Boolean(selected.job?.is_demo) ||
                        !emailAuthorized ||
                        !emailTo.trim() ||
                        selected.email_status === 'sent' ||
                        (selected.application_method === 'FORM_THEN_EMAIL' &&
                          selected.form_status !== 'completed')
                      }
                      onClick={() => handleSendEmail(selected)}
                      className="btn-primary py-2 text-xs"
                    >
                      <Send className="h-3.5 w-3.5" />
                      {selected.email_status === 'sent'
                        ? 'Already sent'
                        : selected.job?.is_demo
                          ? 'Disabled for demo listing'
                          : 'Send authorized email'}
                    </button>
                  </div>
                </div>
              )}

              {activeTab === 'events' && (
                <div className="mt-4 space-y-2.5">
                  {events.length === 0 ? (
                    <p className="rounded-[12px] border border-line bg-subtle/50 p-4 text-xs text-muted">
                      No execution events recorded yet.
                    </p>
                  ) : (
                    events.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex items-start gap-3 rounded-[12px] border border-line bg-subtle/50 p-3"
                      >
                        <History className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted" />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-medium capitalize text-ink">
                              {ev.event_type.replace(/_/g, ' ')}
                            </span>
                            <span className="text-[10px] text-muted">
                              {formatRelativeDate(ev.created_at)}
                            </span>
                          </div>
                          <p className="mt-0.5 text-xs text-muted">{ev.message}</p>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
