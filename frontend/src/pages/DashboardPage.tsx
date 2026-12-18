import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  FileText,
  MapPin,
  RefreshCw,
  Search,
  Sparkles,
} from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { JobCard } from '../components/JobCard';
import { CardSkeleton } from '../components/LoadingSkeleton';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useSavedJobs } from '../hooks/useSavedJobs';
import {
  ApiError,
  fetchApprovals,
  fetchLastSyncStatus,
  fetchMatchedJobs,
  syncJobs,
} from '../services/api';
import type { ApprovalStatus, JobMatch, LastSyncInfo, PriorityTier } from '../types/api';
import {
  computeProfileCompletion,
  formatRelativeDate,
  getFirstName,
  getLatestResume,
} from '../utils/format';

export function DashboardPage() {
  const { user, profile, resumes } = useAuth();
  const { showToast } = useToast();
  const { isSaved, toggleSaved } = useSavedJobs(user?.id);

  const [matches, setMatches] = useState<JobMatch[]>([]);
  const [approvalMap, setApprovalMap] = useState<Record<string, ApprovalStatus>>({});
  const [lastSync, setLastSync] = useState<LastSyncInfo | null>(null);
  const [tierFilter, setTierFilter] = useState<'All' | PriorityTier>('All');
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');

  // Local search & quick filter state
  const [query, setQuery] = useState('');
  const [locationFilter, setLocationFilter] = useState('');
  const [employmentFilter, setEmploymentFilter] = useState('');
  const [minScore, setMinScore] = useState(0);

  const latestResume = useMemo(() => getLatestResume(resumes), [resumes]);
  const completion = computeProfileCompletion(profile, resumes.length);
  const firstName = getFirstName(profile?.full_name || user?.name);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [matchRes, approvalRes, syncInfo] = await Promise.all([
        fetchMatchedJobs({ limit: 50 }),
        fetchApprovals(),
        fetchLastSyncStatus(),
      ]);
      setMatches(matchRes.items);
      setLastSync(syncInfo);
      const map: Record<string, ApprovalStatus> = {};
      for (const a of approvalRes.items) {
        map[a.job_id] = a.status;
      }
      setApprovalMap(map);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : 'Unable to load your job recommendations right now.',
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const result = await syncJobs();
      showToast(
        result.used_demo_fallback
          ? `Synced ${result.total_jobs} demo listings (no external board configured).`
          : `Synced ${result.fetched_count} jobs from configured boards.`,
        'info',
      );
      await loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Job sync failed.', 'error');
    } finally {
      setSyncing(false);
    }
  };

  const filteredMatches = useMemo(() => {
    return matches.filter((m) => {
      if (tierFilter !== 'All' && (m.priority_tier || 'Good Match') !== tierFilter) return false;
      if (m.match_score < minScore) return false;
      if (query.trim()) {
        const q = query.trim().toLowerCase();
        const hay = `${m.job.title} ${m.job.company} ${m.job.description}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (locationFilter.trim()) {
        if (!m.job.location.toLowerCase().includes(locationFilter.trim().toLowerCase())) {
          return false;
        }
      }
      if (employmentFilter) {
        if (m.job.employment_type.toLowerCase() !== employmentFilter.toLowerCase()) {
          return false;
        }
      }
      return true;
    });
  }, [matches, query, locationFilter, employmentFilter, minScore, tierFilter]);

  const pendingApprovalsCount = useMemo(
    () => matches.filter((m) => !approvalMap[m.job_id]).length,
    [matches, approvalMap],
  );
  const strongMatchesCount = useMemo(
    () => matches.filter((m) => m.match_score >= 70).length,
    [matches],
  );
  const hasDemoListings = useMemo(
    () => matches.some((m) => m.job.is_demo),
    [matches],
  );

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Welcome Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink sm:text-[32px]">
            Welcome back, {firstName}
          </h1>
          <p className="mt-1 text-sm text-muted">
            {matches.length > 0
              ? `We ranked ${matches.length} opportunities by suitability and eligibility.`
              : 'Sync opportunities and upload your resume to see ranked matches.'}
            {lastSync?.finished_at && (
              <span className="ml-2 text-xs text-muted/85">
                · Last sync: {formatRelativeDate(lastSync.finished_at)}
              </span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleSync}
            disabled={syncing}
            className="btn-secondary"
          >
            <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
            {syncing ? 'Syncing...' : 'Sync jobs'}
          </button>
          <Link to="/approvals" className="btn-primary">
            Review approvals
            {pendingApprovalsCount > 0 && (
              <span className="rounded-full bg-white/20 px-2 py-0.5 text-[11px] font-semibold tabular">
                {pendingApprovalsCount}
              </span>
            )}
          </Link>
        </div>
      </div>

      {/* Compact Status Strip */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card flex items-center justify-between p-4">
          <div>
            <p className="text-xs font-medium text-muted">Strong matches (70%+)</p>
            <p className="mt-1 text-2xl font-light tabular text-ink">{strongMatchesCount}</p>
          </div>
          <span className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-success-soft text-success">
            <Sparkles className="h-4 w-4" />
          </span>
        </div>
        <div className="card flex items-center justify-between p-4">
          <div>
            <p className="text-xs font-medium text-muted">Awaiting approval</p>
            <p className="mt-1 text-2xl font-light tabular text-ink">{pendingApprovalsCount}</p>
          </div>
          <span className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-accent-soft text-accent">
            <CheckCircle2 className="h-4 w-4" />
          </span>
        </div>
        <Link
          to="/resume"
          className="card flex items-center justify-between p-4 transition-colors hover:border-ink/20"
        >
          <div className="min-w-0 pr-2">
            <p className="text-xs font-medium text-muted">Resume status</p>
            <p className="mt-1 truncate text-sm font-medium text-ink">
              {latestResume ? latestResume.filename : 'Not uploaded'}
            </p>
          </div>
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-subtle text-ink">
            <FileText className="h-4 w-4" />
          </span>
        </Link>
        <Link
          to={profile ? '/profile' : '/onboarding'}
          className="card flex items-center justify-between p-4 transition-colors hover:border-ink/20"
        >
          <div>
            <p className="text-xs font-medium text-muted">Profile completion</p>
            <p className="mt-1 text-2xl font-light tabular text-ink">{completion}%</p>
          </div>
          <ArrowRight className="h-4 w-4 text-muted" />
        </Link>
      </div>

      {/* Setup Banner if profile or resume missing */}
      {(!profile || !latestResume) && (
        <div className="card flex flex-col justify-between gap-4 border-accent/20 bg-accent-soft/50 p-4 sm:flex-row sm:items-center">
          <div>
            <p className="text-sm font-medium text-ink">
              Improve your match accuracy
            </p>
            <p className="mt-0.5 text-xs text-muted">
              {!profile && !latestResume
                ? 'Complete your profile and upload a PDF/DOCX resume for accurate skill matching.'
                : !profile
                  ? 'Add your skills, experience, and target roles to unlock personalized scoring.'
                  : 'Upload your latest PDF or DOCX resume so ApplyFlow can detect your full skill set.'}
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            {!profile && (
              <Link to="/onboarding" className="btn-primary py-2 text-xs">
                Complete profile
              </Link>
            )}
            {!latestResume && (
              <Link to="/resume" className="btn-secondary py-2 text-xs">
                Upload resume
              </Link>
            )}
          </div>
        </div>
      )}

      {/* Search Panel (Talentry-inspired horizontal white card) */}
      <div className="card p-3 sm:p-4">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="relative md:col-span-5">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input
              type="text"
              className="input-field pl-10"
              placeholder="Job title, company, or keyword..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <div className="relative md:col-span-3">
            <MapPin className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input
              type="text"
              className="input-field pl-10"
              placeholder="Location (e.g. Remote)"
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
            />
          </div>
          <div className="md:col-span-2">
            <select
              className="input-field"
              value={employmentFilter}
              onChange={(e) => setEmploymentFilter(e.target.value)}
              aria-label="Filter by employment type"
            >
              <option value="">All types</option>
              <option value="Full-time">Full-time</option>
              <option value="Part-time">Part-time</option>
              <option value="Internship">Internship</option>
              <option value="Contract">Contract</option>
            </select>
          </div>
          <div className="md:col-span-2">
            <select
              className="input-field"
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              aria-label="Filter by minimum match score"
            >
              <option value={0}>Any score</option>
              <option value={50}>50%+ match</option>
              <option value={70}>70%+ match</option>
              <option value={85}>85%+ match</option>
            </select>
          </div>
        </div>
      </div>

      {/* Results Header & Priority Tabs */}
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-[12px] border border-line bg-surface p-1">
            {(['All', 'High Priority', 'Good Match', 'Low Match'] as const).map((tier) => (
              <button
                key={tier}
                type="button"
                onClick={() => setTierFilter(tier)}
                className={`rounded-[9px] px-3 py-1 text-xs font-medium transition-colors ${
                  tierFilter === tier ? 'bg-primary text-white' : 'text-muted hover:text-ink'
                }`}
              >
                {tier}
              </button>
            ))}
          </div>
          {hasDemoListings && (
            <span className="rounded-full border border-warning/25 bg-warning-soft px-2.5 py-0.5 text-[11px] font-medium text-warning">
              Includes clearly labeled demo listings
            </span>
          )}
        </div>
        {(query || locationFilter || employmentFilter || minScore > 0 || tierFilter !== 'All') && (
          <button
            type="button"
            onClick={() => {
              setQuery('');
              setLocationFilter('');
              setEmploymentFilter('');
              setMinScore(0);
              setTierFilter('All');
            }}
            className="text-xs font-medium text-accent hover:underline"
          >
            Clear filters
          </button>
        )}
      </div>

      {/* Error State */}
      {error && (
        <div className="card border-danger/20 bg-danger-soft p-5 text-sm text-danger">
          <p className="font-medium">Could not load matched jobs</p>
          <p className="mt-1 text-danger/85">{error}</p>
          <button type="button" onClick={loadData} className="btn-secondary mt-3 text-xs">
            Try again
          </button>
        </div>
      )}

      {/* Content */}
      {loading ? (
        <CardSkeleton count={4} />
      ) : filteredMatches.length === 0 ? (
        <EmptyState
          icon={Search}
          title={matches.length === 0 ? 'No jobs discovered yet' : 'No matches fit these filters'}
          description={
            matches.length === 0
              ? 'Click "Sync jobs" to load opportunities from configured Greenhouse boards or clearly labeled demo listings.'
              : 'Try broadening your search keywords, location, or minimum match score.'
          }
          action={
            matches.length === 0 ? (
              <button type="button" onClick={handleSync} disabled={syncing} className="btn-primary">
                <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
                Sync jobs
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {filteredMatches.map((match) => (
            <JobCard
              key={match.job_id}
              job={match.job}
              match={match}
              saved={isSaved(match.job_id)}
              onToggleSave={(id) => {
                const added = toggleSaved(id);
                showToast(added ? 'Saved to your bookmarks.' : 'Removed from bookmarks.', 'info');
              }}
              approvalStatus={approvalMap[match.job_id]}
            />
          ))}
        </div>
      )}
    </div>
  );
}
