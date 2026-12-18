import React, { useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { EmptyState } from '../components/EmptyState';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ApiError, deleteResume, uploadResume } from '../services/api';
import { formatDate, formatFileSize, getLatestResume } from '../utils/format';

const MAX_MB = 5;

export function ResumePage() {
  const { resumes, setResumes, profile } = useAuth();
  const { showToast } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState('');
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const latest = getLatestResume(resumes);

  const handleFile = async (file: File) => {
    setError('');
    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.pdf') && !lower.endsWith('.docx')) {
      setError('Unsupported file format. Please upload a PDF (.pdf) or DOCX (.docx) file.');
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`File exceeds the maximum allowed size of ${MAX_MB} MB.`);
      return;
    }

    setUploading(true);
    setProgress(10);
    try {
      const uploaded = await uploadResume(file, (pct) => setProgress(pct));
      setResumes((prev) => [uploaded, ...prev]);
      showToast('Resume uploaded and skills extracted successfully.', 'success');
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : 'Failed to upload resume.');
    } finally {
      setUploading(false);
      setProgress(0);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  };

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    try {
      await deleteResume(id);
      setResumes((prev) => prev.filter((r) => r.id !== id));
      showToast('Resume removed.', 'info');
    } catch (err) {
      showToast(err instanceof ApiError ? err.detail : 'Unable to delete resume.', 'error');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-[28px] font-light tracking-[-0.025em] text-ink">My Resume</h1>
        <p className="mt-1 text-sm text-muted">
          Upload a PDF or DOCX resume to power transparent skill matching and tailored drafts.
        </p>
      </div>

      {/* Upload Zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`card flex flex-col items-center justify-center border-2 border-dashed px-6 py-12 text-center transition-colors ${
          dragging ? 'border-accent bg-accent-soft/40' : 'border-line bg-surface'
        }`}
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-full border border-line bg-subtle text-ink">
          <UploadCloud className="h-5 w-5" />
        </div>
        <h2 className="mt-4 text-[15px] font-medium text-ink">
          {latest ? 'Upload a new resume version' : 'Upload your resume'}
        </h2>
        <p className="mt-1 text-xs text-muted">
          Drag and drop your PDF or DOCX file here, or browse from your device (max {MAX_MB} MB).
        </p>

        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) handleFile(file);
          }}
        />

        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
          className="btn-primary mt-5"
        >
          {uploading ? 'Processing resume...' : latest ? 'Replace / Upload file' : 'Choose file'}
        </button>

        {uploading && (
          <div className="mt-4 w-full max-w-xs">
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle">
              <div
                className="h-full rounded-full bg-primary transition-all duration-200"
                style={{ width: `${Math.max(15, progress)}%` }}
              />
            </div>
            <p className="mt-1.5 text-[11px] text-muted">Extracting text and skills...</p>
          </div>
        )}

        {error && (
          <div className="mt-4 flex items-center gap-2 rounded-control border border-danger/20 bg-danger-soft px-3.5 py-2 text-xs text-danger">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* Review Note */}
      <div className="rounded-[12px] border border-line bg-surface px-4 py-3 text-xs text-muted">
        <strong className="font-medium text-ink">Please review extracted details.</strong> Automated
        text extraction may miss formatting nuances. You can always refine your skills, education,
        and experience in your Profile.
      </div>

      {/* Active Resume Details */}
      {!latest ? (
        <EmptyState
          icon={FileText}
          title="No resume uploaded yet"
          description="Upload a PDF or DOCX resume to extract your skills and improve job match accuracy."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="card p-6 lg:col-span-7">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] bg-success-soft text-success">
                  <CheckCircle2 className="h-5 w-5" />
                </span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{latest.filename}</p>
                  <p className="mt-0.5 text-xs text-muted">
                    {formatFileSize(latest.file_size_bytes)} · Uploaded {formatDate(latest.uploaded_at)}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => handleDelete(latest.id)}
                disabled={deletingId === latest.id}
                className="btn-ghost text-danger hover:bg-danger-soft hover:text-danger"
                aria-label="Delete resume"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-5 border-t border-line pt-5">
              <p className="text-xs font-medium text-muted">
                Extracted skills ({latest.skills_extracted.length}) · Mode:{' '}
                {latest.skill_extraction_mode}
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {latest.skills_extracted.length > 0 ? (
                  latest.skills_extracted.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-full border border-line bg-subtle px-2.5 py-1 text-xs font-medium text-ink"
                    >
                      {skill}
                    </span>
                  ))
                ) : (
                  <p className="text-xs text-muted">
                    No catalog skills detected automatically. Add skills in your Profile.
                  </p>
                )}
              </div>
            </div>

            <div className="mt-5 border-t border-line pt-5">
              <p className="text-xs font-medium text-muted">Extracted text preview</p>
              <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-[12px] border border-line bg-subtle/60 p-4 font-sans text-xs leading-relaxed text-ink/85">
                {latest.extracted_text}
              </pre>
            </div>
          </div>

          <div className="space-y-4 lg:col-span-5">
            <div className="card p-6">
              <h3 className="text-[15px] font-medium text-ink">Profile summary</h3>
              <dl className="mt-4 space-y-3 text-sm">
                <div>
                  <dt className="text-xs text-muted">Education</dt>
                  <dd className="font-medium text-ink">
                    {profile?.degree || profile?.education || 'Not set'}
                    {profile?.university ? ` — ${profile.university}` : ''}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted">Experience</dt>
                  <dd className="font-medium text-ink">
                    {profile ? `${profile.experience_years} year(s)` : 'Not set'}
                  </dd>
                </div>
              </dl>
            </div>

            {resumes.length > 1 && (
              <div className="card p-6">
                <h3 className="text-[15px] font-medium text-ink">Previous uploads</h3>
                <ul className="mt-3 space-y-2.5">
                  {resumes.slice(1).map((item) => (
                    <li
                      key={item.id}
                      className="flex items-center justify-between gap-3 rounded-[10px] border border-line bg-subtle/50 px-3 py-2"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium text-ink">{item.filename}</p>
                        <p className="text-[11px] text-muted">{formatDate(item.uploaded_at)}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDelete(item.id)}
                        disabled={deletingId === item.id}
                        className="rounded p-1 text-muted hover:bg-danger-soft hover:text-danger"
                        aria-label={`Delete ${item.filename}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
