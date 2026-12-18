import { Bookmark, ArrowUpRight, MapPin, Briefcase, Clock } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { ApprovalStatus, Job, JobMatch } from '../types/api';
import { cleanJobTitle, formatRelativeDate } from '../utils/format';
import { CompanyAvatar } from './CompanyAvatar';
import { ApprovalStatusBadge, MatchBadge, PriorityBadge, SourceBadge } from './StatusBadge';

interface JobCardProps {
  job: Job;
  match?: JobMatch;
  saved: boolean;
  onToggleSave: (jobId: string) => void;
  approvalStatus?: ApprovalStatus;
}

export function JobCard({ job, match, saved, onToggleSave, approvalStatus }: JobCardProps) {
  const title = cleanJobTitle(job.title);
  const matchedSkills = match?.matched_skills || [];
  const missingSkills = match?.missing_skills || [];

  return (
    <article className="card group flex flex-col p-5 transition-all duration-150 hover:border-ink/20">
      <div className="flex items-start gap-3.5">
        <CompanyAvatar company={job.company} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="truncate text-xs font-medium text-muted">{job.company}</p>
            <SourceBadge isDemo={job.is_demo} source={job.source} />
          </div>
          <h3 className="mt-0.5 line-clamp-1 text-[16px] font-medium tracking-[-0.01em] text-ink">
            <Link to={`/jobs/${job.id}`} className="hover:underline">
              {title}
            </Link>
          </h3>
        </div>
        <button
          type="button"
          onClick={() => onToggleSave(job.id)}
          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-[10px] border transition-colors ${
            saved
              ? 'border-ink/20 bg-subtle text-ink'
              : 'border-line bg-surface text-muted hover:bg-subtle hover:text-ink'
          }`}
          aria-label={saved ? 'Remove bookmark' : 'Save job'}
          title={saved ? 'Saved locally' : 'Save job'}
        >
          <Bookmark className="h-4 w-4" fill={saved ? 'currentColor' : 'none'} />
        </button>
      </div>

      {/* Meta strip */}
      <div className="mt-3.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted">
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
          {formatRelativeDate(job.posted_at)}
        </span>
      </div>

      {/* Match summary or description preview */}
      {match ? (
        <div className="mt-4 rounded-[12px] border border-line/80 bg-subtle/70 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <MatchBadge score={match.match_score} />
              <PriorityBadge tier={match.priority_tier} />
            </div>
            <span className="text-[11px] text-muted">
              {match.matching_mode === 'deterministic' ? 'Suitability score' : 'AI-assisted score'}
            </span>
          </div>
          <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-ink/80">
            {match.explanation}
          </p>
        </div>
      ) : (
        <p className="mt-4 line-clamp-2 text-sm leading-relaxed text-muted">
          {job.description}
        </p>
      )}

      {/* Skill chips */}
      {(matchedSkills.length > 0 || missingSkills.length > 0) && (
        <div className="mt-3.5 flex flex-wrap gap-1.5">
          {matchedSkills.slice(0, 4).map((skill) => (
            <span
              key={`m-${skill}`}
              className="rounded-full bg-success-soft px-2.5 py-0.5 text-[11px] font-medium text-success"
            >
              {skill}
            </span>
          ))}
          {missingSkills.slice(0, 2).map((skill) => (
            <span
              key={`x-${skill}`}
              className="rounded-full bg-warning-soft px-2.5 py-0.5 text-[11px] font-medium text-warning"
            >
              Missing: {skill}
            </span>
          ))}
          {matchedSkills.length + missingSkills.length > 6 && (
            <span className="rounded-full bg-subtle px-2 py-0.5 text-[11px] text-muted">
              +{matchedSkills.length + missingSkills.length - 6} more
            </span>
          )}
        </div>
      )}

      {/* Footer actions */}
      <div className="mt-auto flex items-center justify-between gap-3 pt-5">
        <div>
          {approvalStatus ? (
            <ApprovalStatusBadge status={approvalStatus} />
          ) : (
            <span className="text-xs text-muted">
              {match ? match.experience_compatibility.split('(')[0].trim() : 'Review match details'}
            </span>
          )}
        </div>
        <Link
          to={`/jobs/${job.id}`}
          className="inline-flex items-center gap-1.5 rounded-control bg-primary px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-primary-hover"
        >
          View details
          <ArrowUpRight className="h-3.5 w-3.5" />
        </Link>
      </div>
    </article>
  );
}
