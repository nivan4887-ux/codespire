import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Check, Globe, LogOut, Mail, Plus, ShieldCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import {
  ApiError,
  addJobSource,
  connectGmail,
  createProfile,
  disconnectGmail,
  fetchGmailStatus,
  fetchHealth,
  fetchJobSources,
  toggleJobSource,
  updateProfile,
} from '../services/api';
import type { GmailStatus, HealthData, JobSource } from '../types/api';
import { parseCsvInput } from '../utils/format';

export function ProfileSettingsPage({ mode }: { mode: 'profile' | 'settings' }) {
  const { user, profile, setProfile, logout } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState(profile?.full_name || user?.name || '');
  const [education, setEducation] = useState(profile?.education || 'Undergraduate');
  const [degree, setDegree] = useState(profile?.degree || '');
  const [university, setUniversity] = useState(profile?.university || '');
  const [graduationYear, setGraduationYear] = useState(
    profile?.graduation_year ? String(profile.graduation_year) : '',
  );
  const [skillsInput, setSkillsInput] = useState((profile?.skills || []).join(', '));
  const [experienceYears, setExperienceYears] = useState(String(profile?.experience_years ?? 0));
  const [experienceDescription, setExperienceDescription] = useState(
    profile?.experience_description || '',
  );
  const [preferredRolesInput, setPreferredRolesInput] = useState(
    (profile?.preferred_roles || []).join(', '),
  );
  const [preferredLocationsInput, setPreferredLocationsInput] = useState(
    (profile?.preferred_locations || []).join(', '),
  );
  const [preferredSalary, setPreferredSalary] = useState(profile?.preferred_salary || '');
  const [employmentType, setEmploymentType] = useState(profile?.employment_type || 'Full-time');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [health, setHealth] = useState<HealthData | null>(null);
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [sources, setSources] = useState<JobSource[]>([]);
  const [newSourceType, setNewSourceType] = useState<'greenhouse' | 'lever'>('greenhouse');
  const [newSourceSlug, setNewSourceSlug] = useState('');
  const [addingSource, setAddingSource] = useState(false);

  useEffect(() => {
    setFullName(profile?.full_name || user?.name || '');
    setEducation(profile?.education || 'Undergraduate');
    setDegree(profile?.degree || '');
    setUniversity(profile?.university || '');
    setGraduationYear(profile?.graduation_year ? String(profile.graduation_year) : '');
    setSkillsInput((profile?.skills || []).join(', '));
    setExperienceYears(String(profile?.experience_years ?? 0));
    setExperienceDescription(profile?.experience_description || '');
    setPreferredRolesInput((profile?.preferred_roles || []).join(', '));
    setPreferredLocationsInput((profile?.preferred_locations || []).join(', '));
    setPreferredSalary(profile?.preferred_salary || '');
    setEmploymentType(profile?.employment_type || 'Full-time');
  }, [profile, user]);

  useEffect(() => {
    if (mode === 'settings') {
      fetchHealth().then(setHealth).catch(() => setHealth(null));
      fetchGmailStatus().then(setGmail).catch(() => setGmail(null));
      fetchJobSources().then(setSources).catch(() => setSources([]));
    }
  }, [mode]);

  const handleAddSource = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSourceSlug.trim()) return;
    setAddingSource(true);
    try {
      const created = await addJobSource({
        source_type: newSourceType,
        identifier: newSourceSlug.trim(),
      });
      setSources((prev) => [created, ...prev]);
      setNewSourceSlug('');
      showToast(`Added ${created.source_type} source: ${created.identifier}.`, 'success');
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Could not add source.', 'error');
    } finally {
      setAddingSource(false);
    }
  };

  const handleConnectGmail = async () => {
    try {
      const { auth_url } = await connectGmail();
      window.location.href = auth_url;
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Gmail OAuth is not configured.', 'error');
    }
  };

  const handleDisconnectGmail = async () => {
    try {
      await disconnectGmail();
      setGmail((prev) => (prev ? { ...prev, connected: false, email_address: null } : null));
      showToast('Gmail disconnected.', 'info');
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Failed to disconnect Gmail.', 'error');
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (fullName.trim().length < 2) {
      setError('Full name must be at least 2 characters.');
      return;
    }

    setSaving(true);
    const payload = {
      full_name: fullName.trim(),
      education: education.trim(),
      degree: degree.trim(),
      university: university.trim(),
      graduation_year: graduationYear.trim() ? Number(graduationYear) : null,
      skills: parseCsvInput(skillsInput),
      experience_years: Number(experienceYears) || 0,
      experience_description: experienceDescription.trim(),
      preferred_roles: parseCsvInput(preferredRolesInput),
      preferred_locations: parseCsvInput(preferredLocationsInput),
      preferred_salary: preferredSalary.trim(),
      employment_type: employmentType,
    };

    try {
      const saved = profile ? await updateProfile(payload) : await createProfile(payload);
      setProfile(saved);
      showToast('Profile updated successfully.', 'success');
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Unable to save profile.');
    } finally {
      setSaving(false);
    }
  };

  if (mode === 'settings') {
    return (
      <div className="max-w-[720px] space-y-6 animate-fade-in">
        <div>
          <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink">Settings</h1>
          <p className="mt-1 text-sm text-muted">
            Manage your account session and check backend service status.
          </p>
        </div>

        <div className="card p-6">
          <h2 className="text-[15px] font-medium text-ink">Account</h2>
          <dl className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs text-muted">Name</dt>
              <dd className="mt-0.5 text-sm font-medium text-ink">{user?.name || '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Email</dt>
              <dd className="mt-0.5 text-sm font-medium text-ink">{user?.email || '—'}</dd>
            </div>
          </dl>
          <div className="mt-6 border-t border-line pt-4">
            <button
              type="button"
              onClick={() => {
                logout();
                navigate('/login');
              }}
              className="btn-secondary text-danger hover:bg-danger-soft"
            >
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
          </div>
        </div>

        <div className="card p-6">
          <div className="flex items-center gap-2">
            <Mail className="h-4 w-4 text-accent" />
            <h2 className="text-[15px] font-medium text-ink">Gmail OAuth (email applications)</h2>
          </div>
          <p className="mt-1.5 text-xs text-muted">
            Authorize ApplyFlow to send approved email applications directly from your Gmail
            account. Tokens are encrypted at rest and never exposed to the browser.
          </p>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs font-medium text-ink">
              {gmail?.connected
                ? `Connected: ${gmail.email_address}`
                : gmail?.oauth_configured
                  ? 'Not connected'
                  : 'OAuth credentials not configured in backend/.env'}
            </span>
            {gmail?.connected ? (
              <button type="button" onClick={handleDisconnectGmail} className="btn-secondary py-2 text-xs">
                Disconnect
              </button>
            ) : (
              <button
                type="button"
                disabled={!gmail?.oauth_configured}
                onClick={handleConnectGmail}
                className="btn-primary py-2 text-xs"
              >
                Connect Gmail
              </button>
            )}
          </div>
        </div>

        <div className="card p-6">
          <div className="flex items-center gap-2">
            <Globe className="h-4 w-4 text-ink" />
            <h2 className="text-[15px] font-medium text-ink">Job discovery sources</h2>
          </div>
          <p className="mt-1.5 text-xs text-muted">
            Add public Greenhouse board tokens or Lever company slugs to pull real job postings.
          </p>
          <form onSubmit={handleAddSource} className="mt-4 flex flex-wrap gap-2">
            <select
              value={newSourceType}
              onChange={(e) => setNewSourceType(e.target.value as 'greenhouse' | 'lever')}
              className="input-field w-auto py-2 text-xs"
            >
              <option value="greenhouse">Greenhouse</option>
              <option value="lever">Lever</option>
            </select>
            <input
              className="input-field min-w-[180px] flex-1 py-2 text-xs"
              placeholder="Board slug (e.g. stripe)"
              value={newSourceSlug}
              onChange={(e) => setNewSourceSlug(e.target.value)}
            />
            <button type="submit" disabled={addingSource} className="btn-primary py-2 text-xs">
              <Plus className="h-3.5 w-3.5" />
              Add source
            </button>
          </form>
          {sources.length > 0 && (
            <ul className="mt-4 divide-y divide-line rounded-[12px] border border-line">
              {sources.map((src) => (
                <li key={src.id} className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs">
                  <div>
                    <span className="font-medium capitalize text-ink">{src.source_type}</span>
                    <span className="mx-1.5 text-muted">·</span>
                    <span className="text-ink">{src.identifier}</span>
                    <p className="text-[11px] text-muted">Last status: {src.last_status}</p>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      const updated = await toggleJobSource(src.id, !src.enabled);
                      setSources((prev) => prev.map((s) => (s.id === src.id ? updated : s)));
                    }}
                    className={src.enabled ? 'btn-secondary py-1 text-[11px]' : 'btn-primary py-1 text-[11px]'}
                  >
                    {src.enabled ? 'Disable' : 'Enable'}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card p-6">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-success" />
            <h2 className="text-[15px] font-medium text-ink">Backend connectivity</h2>
          </div>
          {health ? (
            <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-3">
              <div>
                <dt className="text-xs text-muted">Database</dt>
                <dd className="mt-0.5 font-medium text-ink">
                  {health.database.connected ? 'Connected' : 'Disconnected'} (
                  {health.database.database_name})
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Matching mode</dt>
                <dd className="mt-0.5 font-medium text-ink">
                  {health.ai_matching.gemini_configured
                    ? 'Gemini + deterministic'
                    : 'Deterministic fallback'}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Job sources</dt>
                <dd className="mt-0.5 font-medium text-ink">
                  {health.job_discovery.greenhouse_boards_configured > 0
                    ? `${health.job_discovery.greenhouse_boards_configured} Greenhouse board(s)`
                    : 'Demo fallback active'}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="mt-3 text-xs text-muted">Unable to fetch live backend health status.</p>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-[780px] space-y-6 animate-fade-in">
      <div>
        <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink">Profile</h1>
        <p className="mt-1 text-sm text-muted">
          Keep your education, skills, and job preferences accurate for transparent match scores.
        </p>
      </div>

      <form onSubmit={handleSave} className="card space-y-6 p-6 sm:p-8">
        {error && (
          <div className="rounded-control border border-danger/20 bg-danger-soft px-3.5 py-2.5 text-sm text-danger">
            {error}
          </div>
        )}

        <section className="space-y-4">
          <h2 className="text-[15px] font-medium text-ink">Personal & education</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="prof-name" className="label-text">
                Full name
              </label>
              <input
                id="prof-name"
                className="input-field"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>
            <div>
              <label htmlFor="prof-edu" className="label-text">
                Education level
              </label>
              <select
                id="prof-edu"
                className="input-field"
                value={education}
                onChange={(e) => setEducation(e.target.value)}
              >
                <option>High School</option>
                <option>Associate</option>
                <option>Undergraduate</option>
                <option>Graduate / Master's</option>
                <option>Doctorate / PhD</option>
                <option>Self-taught / Bootcamp</option>
              </select>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="prof-degree" className="label-text">
                Degree
              </label>
              <input
                id="prof-degree"
                className="input-field"
                value={degree}
                onChange={(e) => setDegree(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="prof-univ" className="label-text">
                University
              </label>
              <input
                id="prof-univ"
                className="input-field"
                value={university}
                onChange={(e) => setUniversity(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="prof-grad" className="label-text">
                Graduation year
              </label>
              <input
                id="prof-grad"
                type="number"
                className="input-field"
                value={graduationYear}
                onChange={(e) => setGraduationYear(e.target.value)}
              />
            </div>
          </div>
        </section>

        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="text-[15px] font-medium text-ink">Skills & experience</h2>
          <div>
            <label htmlFor="prof-skills" className="label-text">
              Skills (comma-separated)
            </label>
            <input
              id="prof-skills"
              className="input-field"
              value={skillsInput}
              onChange={(e) => setSkillsInput(e.target.value)}
              placeholder="Python, FastAPI, React, Docker"
            />
          </div>
          <div>
            <label htmlFor="prof-exp" className="label-text">
              Years of experience
            </label>
            <input
              id="prof-exp"
              type="number"
              min={0}
              max={60}
              step={0.5}
              className="input-field max-w-[180px]"
              value={experienceYears}
              onChange={(e) => setExperienceYears(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="prof-desc" className="label-text">
              Experience description
            </label>
            <textarea
              id="prof-desc"
              rows={4}
              className="input-field resize-none"
              value={experienceDescription}
              onChange={(e) => setExperienceDescription(e.target.value)}
            />
          </div>
        </section>

        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="text-[15px] font-medium text-ink">Job preferences</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="prof-roles" className="label-text">
                Preferred roles (comma-separated)
              </label>
              <input
                id="prof-roles"
                className="input-field"
                value={preferredRolesInput}
                onChange={(e) => setPreferredRolesInput(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="prof-locs" className="label-text">
                Preferred locations (comma-separated)
              </label>
              <input
                id="prof-locs"
                className="input-field"
                value={preferredLocationsInput}
                onChange={(e) => setPreferredLocationsInput(e.target.value)}
              />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="prof-emp" className="label-text">
                Employment type
              </label>
              <select
                id="prof-emp"
                className="input-field"
                value={employmentType}
                onChange={(e) => setEmploymentType(e.target.value)}
              >
                <option value="Full-time">Full-time</option>
                <option value="Part-time">Part-time</option>
                <option value="Internship">Internship</option>
                <option value="Contract">Contract</option>
              </select>
            </div>
            <div>
              <label htmlFor="prof-salary" className="label-text">
                Expected salary
              </label>
              <input
                id="prof-salary"
                className="input-field"
                value={preferredSalary}
                onChange={(e) => setPreferredSalary(e.target.value)}
                placeholder="$90,000 - $120,000"
              />
            </div>
          </div>
        </section>

        <div className="flex justify-end border-t border-line pt-5">
          <button type="submit" disabled={saving} className="btn-primary">
            <Check className="h-4 w-4" />
            {saving ? 'Saving...' : 'Save changes'}
          </button>
        </div>
      </form>
    </div>
  );
}
