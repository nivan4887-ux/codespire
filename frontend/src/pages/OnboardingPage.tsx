import React, { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Plus,
  UploadCloud,
} from 'lucide-react';
import { Logo } from '../components/Logo';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ApiError, createProfile, updateProfile, uploadResume } from '../services/api';
import type { ExtractedProfilePreview } from '../types/api';
import { parseCsvInput } from '../utils/format';

const MAX_MB = 5;

function ReviewTag({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <span className="ml-2 rounded-full border border-warning/30 bg-warning-soft px-2 py-0.5 text-[10px] font-medium text-warning">
      Needs review
    </span>
  );
}

export function OnboardingPage() {
  const { user, profile, setProfile, setResumes } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [step, setStep] = useState<'upload' | 'review'>('upload');
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [uploadedFilename, setUploadedFilename] = useState('');
  const [preview, setPreview] = useState<ExtractedProfilePreview | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  // Editable profile fields
  const [fullName, setFullName] = useState(profile?.full_name || user?.name || '');
  const [phone, setPhone] = useState(profile?.contact_details?.phone || '');
  const [location, setLocation] = useState(profile?.contact_details?.location || '');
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
  const [projectsText, setProjectsText] = useState('');
  const [preferredRoles, setPreferredRoles] = useState<string[]>(profile?.preferred_roles || []);
  const [customRole, setCustomRole] = useState('');
  const [preferredLocationsInput, setPreferredLocationsInput] = useState(
    (profile?.preferred_locations || ['Remote']).join(', '),
  );
  const [employmentType, setEmploymentType] = useState(profile?.employment_type || 'Full-time');
  const [preferredSalary, setPreferredSalary] = useState(profile?.preferred_salary || '');

  const applyExtractedPreview = (data: ExtractedProfilePreview) => {
    const ext = data.extracted;
    setPreview(data);
    // Prefill ONLY evidenced values — never invent missing details!
    if (ext.full_name) setFullName(ext.full_name);
    if (ext.phone) setPhone(ext.phone);
    if (ext.location) setLocation(ext.location);
    if (ext.education) setEducation(ext.education);
    if (ext.degree) setDegree(ext.degree);
    if (ext.university) setUniversity(ext.university);
    if (ext.graduation_year) setGraduationYear(String(ext.graduation_year));
    if (ext.technical_skills.length > 0 || ext.soft_skills.length > 0) {
      setSkillsInput([...ext.technical_skills, ...ext.soft_skills].join(', '));
    }
    if (ext.experience_years !== null) setExperienceYears(String(ext.experience_years));
    if (ext.experience_description) setExperienceDescription(ext.experience_description);
    if (ext.projects.length > 0) setProjectsText(ext.projects.join('\n'));
    if (data.suggestions.preferred_roles.length > 0) {
      setPreferredRoles(data.suggestions.preferred_roles);
    }
  };

  const handleFile = async (file: File) => {
    setError('');
    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.pdf') && !lower.endsWith('.docx')) {
      setError('Unsupported file format. Please upload a PDF (.pdf) or DOCX (.docx) resume.');
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`File exceeds the maximum allowed size of ${MAX_MB} MB.`);
      return;
    }

    setUploading(true);
    setProgress(15);
    try {
      const uploaded = await uploadResume(file, (pct) => setProgress(pct));
      setResumes((prev) => [uploaded, ...prev]);
      setUploadedFilename(uploaded.filename);
      if (uploaded.extracted_profile) {
        applyExtractedPreview(uploaded.extracted_profile);
      }
      showToast('Resume parsed. Review your extracted profile before saving.', 'success');
      setStep('review');
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Unable to parse resume. Please try another file.');
    } finally {
      setUploading(false);
      setProgress(0);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleAddRole = () => {
    const trimmed = customRole.trim();
    if (!trimmed) return;
    if (!preferredRoles.some((r) => r.toLowerCase() === trimmed.toLowerCase())) {
      setPreferredRoles((prev) => [...prev, trimmed]);
    }
    setCustomRole('');
  };

  const toggleSuggestedRole = (role: string) => {
    setPreferredRoles((prev) =>
      prev.some((r) => r.toLowerCase() === role.toLowerCase())
        ? prev.filter((r) => r.toLowerCase() !== role.toLowerCase())
        : [...prev, role],
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (fullName.trim().length < 2) {
      setError('Please enter your full name.');
      return;
    }
    const yr = graduationYear.trim() ? Number(graduationYear) : null;
    if (yr !== null && (Number.isNaN(yr) || yr < 1950 || yr > 2035)) {
      setError('Graduation year must be between 1950 and 2035.');
      return;
    }

    setSaving(true);
    const mergedExp = [
      experienceDescription.trim(),
      projectsText.trim() ? `\nProjects:\n${projectsText.trim()}` : '',
    ]
      .filter(Boolean)
      .join('\n')
      .slice(0, 5000);

    const payload = {
      full_name: fullName.trim(),
      education: education.trim(),
      degree: degree.trim(),
      university: university.trim(),
      graduation_year: yr,
      skills: parseCsvInput(skillsInput),
      experience_years: Math.max(0, Number(experienceYears) || 0),
      experience_description: mergedExp,
      preferred_roles: preferredRoles,
      preferred_locations: parseCsvInput(preferredLocationsInput),
      preferred_salary: preferredSalary.trim(),
      employment_type: employmentType,
      contact_details: {
        ...(profile?.contact_details || {}),
        phone: phone.trim(),
        location: location.trim(),
      },
      onboarding_completed: true,
    };

    try {
      const saved = profile ? await updateProfile(payload) : await createProfile(payload);
      setProfile(saved);
      showToast('Profile confirmed. Your matched jobs are ready.', 'success');
      navigate('/dashboard', { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Unable to save your profile.');
    } finally {
      setSaving(false);
    }
  };

  const needsReview = new Set(preview?.needs_review || []);

  return (
    <div className="min-h-screen bg-canvas px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-[740px]">
        <div className="flex items-center justify-between">
          <Logo to="/dashboard" />
          <div className="flex items-center gap-2 text-xs font-medium text-muted">
            <span className={step === 'upload' ? 'text-ink' : 'text-success'}>
              1. Upload resume
            </span>
            <span>·</span>
            <span className={step === 'review' ? 'text-ink' : ''}>2. Review profile</span>
          </div>
        </div>

        <div className="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-line">
          <div
            className="h-full rounded-full bg-primary transition-all duration-300"
            style={{ width: step === 'upload' ? '50%' : '100%' }}
          />
        </div>

        {step === 'upload' && (
          <div className="card mt-8 p-7 sm:p-10 animate-fade-in">
            <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink">
              Start with your resume
            </h1>
            <p className="mt-2 max-w-lg text-sm leading-relaxed text-muted">
              Upload your PDF or DOCX resume. ApplyFlow extracts only information supported by your
              document so you can review it in seconds—no long blank forms.
            </p>

            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                const f = e.dataTransfer.files?.[0];
                if (f) handleFile(f);
              }}
              className={`mt-7 flex flex-col items-center justify-center rounded-card border-2 border-dashed px-6 py-14 text-center transition-colors ${
                dragging ? 'border-accent bg-accent-soft/40' : 'border-line bg-subtle/40'
              }`}
            >
              <div className="flex h-12 w-12 items-center justify-center rounded-full border border-line bg-surface text-ink">
                <UploadCloud className="h-5 w-5" />
              </div>
              <p className="mt-4 text-sm font-medium text-ink">
                Drag and drop your resume here
              </p>
              <p className="mt-1 text-xs text-muted">PDF or DOCX, up to {MAX_MB} MB</p>

              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleFile(f);
                }}
              />

              <button
                type="button"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
                className="btn-primary mt-5"
              >
                {uploading ? 'Extracting profile...' : 'Choose resume'}
              </button>

              {uploading && (
                <div className="mt-4 w-full max-w-xs">
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-line">
                    <div
                      className="h-full rounded-full bg-primary transition-all duration-200"
                      style={{ width: `${Math.max(15, progress)}%` }}
                    />
                  </div>
                </div>
              )}
            </div>

            {error && (
              <div
                role="alert"
                className="mt-5 flex items-center gap-2 rounded-control border border-danger/20 bg-danger-soft px-3.5 py-2.5 text-sm text-danger"
              >
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="mt-6 flex items-center justify-between text-xs text-muted">
              <span>Your resume is stored privately and never shared.</span>
              <button
                type="button"
                onClick={() => setStep('review')}
                className="font-medium text-ink hover:underline"
              >
                Enter manually instead
              </button>
            </div>
          </div>
        )}

        {step === 'review' && (
          <form onSubmit={handleSave} className="card mt-8 space-y-7 p-6 sm:p-8 animate-fade-in">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-5">
              <div>
                <h1 className="text-[26px] font-light tracking-[-0.025em] text-ink">
                  Review your profile
                </h1>
                <p className="mt-1 text-sm text-muted">
                  Confirm extracted facts, add missing details, and select target roles.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setStep('upload')}
                className="btn-secondary py-2 text-xs"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                {uploadedFilename ? 'Re-upload resume' : 'Upload resume'}
              </button>
            </div>

            {uploadedFilename && (
              <div className="flex items-center gap-2 rounded-control border border-success/25 bg-success-soft px-3.5 py-2.5 text-xs text-ink">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-success" />
                <span>
                  Extracted from <strong>{uploadedFilename}</strong>. Unmatched fields were left
                  blank—nothing was invented.
                </span>
              </div>
            )}

            {preview?.extracted.email_mismatch && (
              <div className="rounded-control border border-warning/30 bg-warning-soft px-3.5 py-2.5 text-xs text-ink">
                Your resume lists <strong>{preview.extracted.email}</strong>, which differs from your
                account email (<strong>{user?.email}</strong>). Your account email will stay
                unchanged.
              </div>
            )}

            {error && (
              <div
                role="alert"
                className="rounded-control border border-danger/20 bg-danger-soft px-3.5 py-2.5 text-sm text-danger"
              >
                {error}
              </div>
            )}

            {/* Personal Information */}
            <section className="space-y-4">
              <h2 className="text-[15px] font-medium text-ink">Personal Information</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="rv-name" className="label-text">
                    Full name *
                    <ReviewTag show={needsReview.has('full_name')} />
                  </label>
                  <input
                    id="rv-name"
                    className="input-field"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label htmlFor="rv-phone" className="label-text">
                    Phone number
                    <ReviewTag show={needsReview.has('phone')} />
                  </label>
                  <input
                    id="rv-phone"
                    className="input-field"
                    placeholder="+1 555 010 0200"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="rv-email" className="label-text">
                    Account email
                  </label>
                  <input
                    id="rv-email"
                    className="input-field bg-subtle text-muted"
                    value={user?.email || ''}
                    disabled
                  />
                </div>
                <div>
                  <label htmlFor="rv-loc" className="label-text">
                    Current location
                  </label>
                  <input
                    id="rv-loc"
                    className="input-field"
                    placeholder="Bengaluru, India"
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                  />
                </div>
              </div>
            </section>

            {/* Education */}
            <section className="space-y-4 border-t border-line pt-6">
              <h2 className="text-[15px] font-medium text-ink">Education</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="rv-edu" className="label-text">
                    Education level
                    <ReviewTag show={needsReview.has('education')} />
                  </label>
                  <select
                    id="rv-edu"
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
                <div>
                  <label htmlFor="rv-degree" className="label-text">
                    Degree
                  </label>
                  <input
                    id="rv-degree"
                    className="input-field"
                    placeholder="B.Tech Computer Science"
                    value={degree}
                    onChange={(e) => setDegree(e.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="rv-univ" className="label-text">
                    University / Institution
                  </label>
                  <input
                    id="rv-univ"
                    className="input-field"
                    value={university}
                    onChange={(e) => setUniversity(e.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="rv-grad" className="label-text">
                    Graduation year
                  </label>
                  <input
                    id="rv-grad"
                    type="number"
                    className="input-field"
                    placeholder="Leave blank if not applicable"
                    value={graduationYear}
                    onChange={(e) => setGraduationYear(e.target.value)}
                  />
                </div>
              </div>
            </section>

            {/* Skills */}
            <section className="space-y-3 border-t border-line pt-6">
              <h2 className="text-[15px] font-medium text-ink">Skills</h2>
              <div>
                <label htmlFor="rv-skills" className="label-text">
                  Extracted & custom skills (comma-separated)
                  <ReviewTag show={needsReview.has('technical_skills')} />
                </label>
                <input
                  id="rv-skills"
                  className="input-field"
                  placeholder="Python, React, TypeScript, SQL"
                  value={skillsInput}
                  onChange={(e) => setSkillsInput(e.target.value)}
                />
              </div>
            </section>

            {/* Experience & Projects */}
            <section className="space-y-4 border-t border-line pt-6">
              <h2 className="text-[15px] font-medium text-ink">Experience & Projects</h2>
              <div>
                <label htmlFor="rv-exp-yrs" className="label-text">
                  Years of experience
                  <ReviewTag show={needsReview.has('experience_years')} />
                </label>
                <input
                  id="rv-exp-yrs"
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
                <label htmlFor="rv-exp-desc" className="label-text">
                  Work experience & internships
                </label>
                <textarea
                  id="rv-exp-desc"
                  rows={4}
                  className="input-field resize-none"
                  value={experienceDescription}
                  onChange={(e) => setExperienceDescription(e.target.value)}
                />
              </div>
              <div>
                <label htmlFor="rv-projects" className="label-text">
                  Projects (optional)
                </label>
                <textarea
                  id="rv-projects"
                  rows={3}
                  className="input-field resize-none"
                  placeholder="Key projects extracted from your resume"
                  value={projectsText}
                  onChange={(e) => setProjectsText(e.target.value)}
                />
              </div>
            </section>

            {/* Career Preferences */}
            <section className="space-y-4 border-t border-line pt-6">
              <h2 className="text-[15px] font-medium text-ink">Career Preferences</h2>
              {preview && preview.suggestions.preferred_roles.length > 0 && (
                <div>
                  <p className="mb-2 text-xs text-muted">
                    Suggested roles (derived from your extracted skills — click to confirm or remove):
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {preview.suggestions.preferred_roles.map((role) => {
                      const active = preferredRoles.some(
                        (r) => r.toLowerCase() === role.toLowerCase(),
                      );
                      return (
                        <button
                          key={role}
                          type="button"
                          onClick={() => toggleSuggestedRole(role)}
                          className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                            active
                              ? 'border-primary bg-primary text-white'
                              : 'border-line bg-subtle text-ink hover:border-ink/30'
                          }`}
                        >
                          {role}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="flex gap-2">
                <input
                  className="input-field flex-1"
                  placeholder="Add another target role (e.g. Junior Frontend Developer)"
                  value={customRole}
                  onChange={(e) => setCustomRole(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleAddRole();
                    }
                  }}
                />
                <button type="button" onClick={handleAddRole} className="btn-secondary">
                  <Plus className="h-4 w-4" />
                  Add
                </button>
              </div>

              {preferredRoles.length > 0 && (
                <p className="text-xs text-muted">
                  Selected target roles:{' '}
                  <span className="font-medium text-ink">{preferredRoles.join(', ')}</span>
                </p>
              )}

              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="rv-pref-loc" className="label-text">
                    Preferred locations
                  </label>
                  <input
                    id="rv-pref-loc"
                    className="input-field"
                    value={preferredLocationsInput}
                    onChange={(e) => setPreferredLocationsInput(e.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="rv-emp" className="label-text">
                    Employment type
                  </label>
                  <select
                    id="rv-emp"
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
                  <label htmlFor="rv-salary" className="label-text">
                    Expected salary (optional)
                  </label>
                  <input
                    id="rv-salary"
                    className="input-field"
                    placeholder="$80,000 - $110,000"
                    value={preferredSalary}
                    onChange={(e) => setPreferredSalary(e.target.value)}
                  />
                </div>
              </div>
            </section>

            <div className="flex items-center justify-end gap-3 border-t border-line pt-5">
              <button
                type="button"
                onClick={() => navigate('/dashboard')}
                className="btn-ghost text-muted"
              >
                Skip for now
              </button>
              <button type="submit" disabled={saving} className="btn-primary">
                <Check className="h-4 w-4" />
                {saving ? 'Saving profile...' : 'Confirm & go to dashboard'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
