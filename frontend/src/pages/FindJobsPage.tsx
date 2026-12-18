import { useCallback, useEffect, useMemo, useState } from 'react';
import { Bookmark, MapPin, RefreshCw, Search } from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { JobCard } from '../components/JobCard';
import { CardSkeleton } from '../components/LoadingSkeleton';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useSavedJobs } from '../hooks/useSavedJobs';
import {
  ApiError,
  fetchApprovals,
  fetchJobs,
  fetchMatchedJobs,
  syncJobs,
} from '../services/api';
import type { ApprovalStatus, Job, JobMatch } from '../types/api';

export function FindJobsPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const { savedIds, isSaved, toggleSaved } = useSavedJobs(user?.id);

  const [jobs, setJobs] = useState<Job[]>([]);
  const [matchMap, setMatchMap] = useState<Record<string, JobMatch>>({});
  const [approvalMap, setApprovalMap] = useState<Record<string, ApprovalStatus>>({});
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');

  const [role, setRole] = useState('');
  const [location, setLocation] = useState('');
  const [employmentType, setEmploymentType] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [savedOnly, setSavedOnly] = useState(false);

  const loadJobs = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [jobsRes, matchedRes, approvalsRes] = await Promise.all([
        fetchJobs({
          role: role.trim() || undefined,
          location: location.trim() || undefined,
          employment_type: employmentType || undefined,
          source: sourceFilter || undefined,
          limit: 100,
        }),
        fetchMatchedJobs({ limit: 100 }).catch(() => ({ items: [], total: 0 })),
        fetchApprovals().catch(() => ({ items: [], total: 0 })),
      ]);

      setJobs(jobsRes.items);
      const mMap: Record<string, JobMatch> = {};
      for (const m of matchedRes.items) mMap[m.job_id] = m;
      setMatchMap(mMap);

      const aMap: Record<string, ApprovalStatus> = {};
      for (const a of approvalsRes.items) aMap[a.job_id] = a.status;
      setApprovalMap(aMap);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Unable to fetch job listings.');
    } finally {
      setLoading(false);
    }
  }, [role, location, employmentType, sourceFilter]);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    loadJobs();
  };

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await syncJobs();
      showToast(
        res.used_demo_fallback
          ? `Synced ${res.total_jobs} demo listings (no external board configured).`
          : `Synced ${res.fetched_count} jobs from external boards.`,
        'info',
      );
      await loadJobs();
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Sync failed.', 'error');
    } finally {
      setSyncing(false);
    }
  };

  const visibleJobs = useMemo(() => {
    if (!savedOnly) return jobs;
    return jobs.filter((j) => savedIds.includes(j.id));
  }, [jobs, savedOnly, savedIds]);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink">Find Jobs</h1>
          <p className="mt-1 text-sm text-muted">
            Search discovered roles with real match scores and clear source labeling.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setSavedOnly((v) => !v)}
            className={savedOnly ? 'btn-primary' : 'btn-secondary'}
          >
            <Bookmark className="h-4 w-4" fill={savedOnly ? 'currentColor' : 'none'} />
            Saved ({savedIds.length})
          </button>
          <button type="button" onClick={handleSync} disabled={syncing} className="btn-secondary">
            <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
            {syncing ? 'Syncing...' : 'Sync jobs'}
          </button>
        </div>
      </div>

      {/* Filter Bar */}
      <form onSubmit={handleSearch} className="card p-4">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="relative md:col-span-4">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input
              type="text"
              className="input-field pl-10"
              placeholder="Role, company, or keyword..."
              value={role}
              onChange={(e) => setRole(e.target.value)}
            />
          </div>
          <div className="relative md:col-span-3">
            <MapPin className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input
              type="text"
              className="input-field pl-10"
              placeholder="Location"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
            />
          </div>
          <div className="md:col-span-2">
            <select
              className="input-field"
              value={employmentType}
              onChange={(e) => setEmploymentType(e.target.value)}
              aria-label="Employment type"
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
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              aria-label="Source"
            >
              <option value="">All sources</option>
              <option value="greenhouse">Greenhouse</option>
              <option value="demo">Demo only</option>
            </select>
          </div>
          <div className="md:col-span-1">
            <button type="submit" className="btn-primary w-full px-3">
              Go
            </button>
          </div>
        </div>
      </form>

      {error && (
        <div className="card border-danger/20 bg-danger-soft p-5 text-sm text-danger">
          {error}
        </div>
      )}

      {loading ? (
        <CardSkeleton count={4} />
      ) : visibleJobs.length === 0 ? (
        <EmptyState
          icon={Search}
          title={savedOnly ? 'No saved jobs yet' : 'No jobs found'}
          description={
            savedOnly
              ? 'Bookmark opportunities from Find Jobs or your Dashboard to review them here.'
              : 'Adjust your filters or sync jobs to load available listings.'
          }
          action={
            !savedOnly ? (
              <button type="button" onClick={handleSync} className="btn-primary">
                Sync jobs
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {visibleJobs.map((job) => (
            <JobCard
              key={job.id}
              job={job}
              match={matchMap[job.id]}
              saved={isSaved(job.id)}
              onToggleSave={(id) => {
                const added = toggleSaved(id);
                showToast(added ? 'Saved to your bookmarks.' : 'Removed from bookmarks.', 'info');
              }}
              approvalStatus={approvalMap[job.id]}
            />
          ))}
        </div>
      )}
    </div>
  );
}
