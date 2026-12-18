import type { Profile, Resume } from '../types/api';

export function getFirstName(fullName: string | undefined | null): string {
  if (!fullName) return 'there';
  const trimmed = fullName.trim();
  return trimmed.split(/\s+/)[0] || 'there';
}

export function getCompanyInitials(company: string): string {
  const cleaned = company.replace(/\(sample\)/gi, '').replace(/demo/gi, '').trim();
  const words = cleaned.split(/\s+/).filter(Boolean);
  if (words.length === 0) return 'AF';
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

export function cleanJobTitle(title: string): string {
  return title.replace(/^\[DEMO\]\s*/i, '').trim();
}

export function formatRelativeDate(iso: string | null | undefined): string {
  if (!iso) return 'Recently';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'Recently';
  const diffMs = Date.now() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  if (diffMins < 1) return 'Just now';
  if (diffMins < 60) return `${diffMins}m ago`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 30) return `${diffDays}d ago`;
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export function formatFileSize(bytes: number): string {
  if (!bytes) return '0 KB';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function computeProfileCompletion(profile: Profile | null, resumeCount: number): number {
  if (!profile) return resumeCount > 0 ? 15 : 0;
  const checks = [
    Boolean(profile.full_name?.trim()),
    Boolean(profile.degree?.trim() || profile.education?.trim()),
    Boolean(profile.university?.trim()),
    profile.skills.length > 0,
    profile.experience_years >= 0 && Boolean(profile.experience_description?.trim()),
    profile.preferred_roles.length > 0,
    profile.preferred_locations.length > 0,
    Boolean(profile.employment_type?.trim()),
    resumeCount > 0,
  ];
  const completed = checks.filter(Boolean).length;
  return Math.round((completed / checks.length) * 100);
}

export function getMatchTone(score: number): {
  text: string;
  bg: string;
  ring: string;
  label: string;
} {
  if (score >= 75) {
    return { text: 'text-success', bg: 'bg-success-soft', ring: 'border-success/20', label: 'Strong match' };
  }
  if (score >= 50) {
    return { text: 'text-accent', bg: 'bg-accent-soft', ring: 'border-accent/20', label: 'Good match' };
  }
  return { text: 'text-warning', bg: 'bg-warning-soft', ring: 'border-warning/25', label: 'Partial match' };
}

export function parseCsvInput(raw: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of raw.split(',')) {
    const cleaned = part.trim();
    const key = cleaned.toLowerCase();
    if (cleaned && !seen.has(key)) {
      seen.add(key);
      out.push(cleaned);
    }
  }
  return out;
}

export function getLatestResume(resumes: Resume[]): Resume | null {
  if (!resumes.length) return null;
  return [...resumes].sort(
    (a, b) => new Date(b.uploaded_at).getTime() - new Date(a.uploaded_at).getTime(),
  )[0];
}
