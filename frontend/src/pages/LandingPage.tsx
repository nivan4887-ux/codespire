import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  CheckSquare,
  FileText,
  Lock,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { Logo } from '../components/Logo';
import { useAuth } from '../context/AuthContext';

const STEPS = [
  {
    number: '01',
    title: 'Build your profile & upload your resume',
    description:
      'Add your education, experience, and target roles. Upload a PDF or DOCX resume to extract skills automatically.',
  },
  {
    number: '02',
    title: 'Review transparent job match scores',
    description:
      'Every role is scored 0–100 against your real skills, experience, location, and role preferences—with clear skill gap notes.',
  },
  {
    number: '03',
    title: 'Approve roles & prepare tailored materials',
    description:
      'Nothing is ever submitted without your approval. Approve a match to generate a grounded resume summary and cover letter.',
  },
];

const FEATURES = [
  {
    icon: SlidersHorizontal,
    title: 'Explainable matching',
    description:
      'Weighted deterministic scoring breaks down skills, experience, role alignment, location, and education—never a black box.',
  },
  {
    icon: FileText,
    title: 'Private resume parsing',
    description:
      'Upload PDF or DOCX files up to 5 MB. Text and skills are extracted cleanly, stored privately, and never exposed to others.',
  },
  {
    icon: CheckSquare,
    title: 'Approval-first workflow',
    description:
      'Approve or reject each recommendation before any application material is prepared. Stay in control of every submission.',
  },
  {
    icon: Sparkles,
    title: 'Grounded application prep',
    description:
      'Tailored resumes and cover letters highlight only your real profile and resume details—never fabricating credentials.',
  },
];

export function LandingPage() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-line bg-surface/90 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between px-4 sm:px-6 lg:px-8">
          <Logo to="/" />
          <nav className="hidden items-center gap-7 text-sm text-muted md:flex">
            <a href="#how-it-works" className="transition-colors hover:text-ink">
              How it works
            </a>
            <a href="#features" className="transition-colors hover:text-ink">
              Features
            </a>
            <a href="#trust" className="transition-colors hover:text-ink">
              Trust & Privacy
            </a>
          </nav>
          <div className="flex items-center gap-2.5">
            {isAuthenticated ? (
              <Link to="/dashboard" className="btn-primary py-2">
                Open Dashboard
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link to="/login" className="btn-ghost text-ink">
                  Sign in
                </Link>
                <Link to="/register" className="btn-primary py-2">
                  Get Started
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="mx-auto max-w-[1200px] px-4 pb-16 pt-14 sm:px-6 lg:px-8 lg:pb-24 lg:pt-20">
        <div className="grid items-center gap-12 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <p className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-xs font-medium text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-success" />
              Career intelligence layer — not another job board
            </p>
            <h1 className="mt-5 text-[38px] font-light leading-[1.12] tracking-[-0.03em] text-ink sm:text-[52px]">
              Your next opportunity starts here.
            </h1>
            <p className="mt-5 max-w-lg text-[16px] leading-relaxed text-muted">
              Find the right opportunity. Let AI handle the preparation. Stay in control.
              ApplyFlow compares open roles with your real skills, explains every match, and
              prepares tailored materials only after you approve.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                to={isAuthenticated ? '/dashboard' : '/register'}
                className="btn-primary px-5 py-3"
              >
                Get Started
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#how-it-works" className="btn-secondary px-5 py-3">
                Explore How It Works
              </a>
            </div>
            <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-muted">
              <span className="inline-flex items-center gap-1.5">
                <Check className="h-3.5 w-3.5 text-success" />
                No auto-submissions
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Check className="h-3.5 w-3.5 text-success" />
                Deterministic fallback scoring
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Check className="h-3.5 w-3.5 text-success" />
                Private resume handling
              </span>
            </div>
          </div>

          {/* Refined Product Preview Card */}
          <div className="lg:col-span-6">
            <div className="card overflow-hidden p-5 sm:p-6">
              <div className="flex items-center justify-between border-b border-line pb-4">
                <div>
                  <p className="text-xs font-medium text-muted">Match Preview</p>
                  <p className="mt-0.5 text-sm font-medium text-ink">
                    Interface preview with sample roles
                  </p>
                </div>
                <span className="rounded-full border border-warning/25 bg-warning-soft px-2.5 py-0.5 text-[11px] font-medium text-warning">
                  Preview
                </span>
              </div>

              <div className="mt-4 space-y-3">
                {[
                  {
                    initials: 'AF',
                    title: 'Backend Python Engineer',
                    meta: 'Remote · Full-time',
                    score: '94%',
                    tone: 'bg-success-soft text-success border-success/20',
                    matched: ['Python', 'FastAPI', 'MongoDB', 'Docker'],
                    missing: 'Kubernetes',
                  },
                  {
                    initials: 'DS',
                    title: 'Full-Stack Developer',
                    meta: 'Hybrid · Full-time',
                    score: '78%',
                    tone: 'bg-success-soft text-success border-success/20',
                    matched: ['React', 'TypeScript', 'Python'],
                    missing: 'PostgreSQL',
                  },
                ].map((item) => (
                  <div
                    key={item.title}
                    className="rounded-[14px] border border-line bg-subtle/60 p-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <div className="flex h-10 w-10 items-center justify-center rounded-[10px] border border-line bg-surface text-xs font-semibold text-ink">
                          {item.initials}
                        </div>
                        <div>
                          <p className="text-sm font-medium text-ink">{item.title}</p>
                          <p className="text-xs text-muted">{item.meta}</p>
                        </div>
                      </div>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-xs font-medium tabular ${item.tone}`}
                      >
                        {item.score} match
                      </span>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {item.matched.map((s) => (
                        <span
                          key={s}
                          className="rounded-full bg-surface px-2.5 py-0.5 text-[11px] font-medium text-ink border border-line"
                        >
                          {s}
                        </span>
                      ))}
                      <span className="rounded-full bg-warning-soft px-2.5 py-0.5 text-[11px] font-medium text-warning">
                        Missing: {item.missing}
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="mt-4 flex items-center justify-between rounded-[12px] border border-line bg-surface px-4 py-3">
                <span className="text-xs text-muted">
                  Ready to approve before generating tailored materials
                </span>
                <span className="rounded-[10px] bg-primary px-3 py-1.5 text-[11px] font-medium text-white">
                  Approve
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="border-t border-line bg-surface py-20">
        <div className="mx-auto max-w-[1200px] px-4 sm:px-6 lg:px-8">
          <div className="max-w-xl">
            <p className="text-xs font-medium uppercase tracking-wider text-muted">How it works</p>
            <h2 className="mt-2 text-3xl font-light tracking-[-0.025em] text-ink">
              A calm, deliberate workflow from discovery to draft.
            </h2>
          </div>

          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {STEPS.map((step) => (
              <div
                key={step.number}
                className="flex flex-col rounded-card border border-line bg-subtle/50 p-6"
              >
                <span className="text-xs font-semibold tabular text-accent">{step.number}</span>
                <h3 className="mt-3 text-[16px] font-medium tracking-[-0.01em] text-ink">
                  {step.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">{step.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Key Features */}
      <section id="features" className="mx-auto max-w-[1200px] px-4 py-20 sm:px-6 lg:px-8">
        <div className="max-w-xl">
          <p className="text-xs font-medium uppercase tracking-wider text-muted">Capabilities</p>
          <h2 className="mt-2 text-3xl font-light tracking-[-0.025em] text-ink">
            Built for clarity, accuracy, and candidate control.
          </h2>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2">
          {FEATURES.map(({ icon: Icon, title, description }) => (
            <div key={title} className="card p-6">
              <div className="flex h-10 w-10 items-center justify-center rounded-[12px] border border-line bg-subtle text-ink">
                <Icon className="h-[18px] w-[18px]" strokeWidth={1.8} />
              </div>
              <h3 className="mt-4 text-[16px] font-medium text-ink">{title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-muted">{description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Trust & Privacy */}
      <section id="trust" className="border-t border-line bg-surface py-16">
        <div className="mx-auto max-w-[1200px] px-4 sm:px-6 lg:px-8">
          <div className="card flex flex-col justify-between gap-8 bg-subtle/60 p-8 md:flex-row md:items-center">
            <div className="max-w-2xl">
              <div className="inline-flex items-center gap-2 text-xs font-medium text-ink">
                <ShieldCheck className="h-4 w-4 text-success" />
                Trust & Privacy Guarantee
              </div>
              <h2 className="mt-2.5 text-2xl font-light tracking-[-0.02em] text-ink">
                You always decide where and when to apply.
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-muted">
                ApplyFlow never submits applications behind your back, never fabricates degrees or
                work history, and never exposes uploaded resume paths. Passwords are hashed with
                bcrypt and sessions are protected with JWT.
              </p>
            </div>
            <div className="flex shrink-0 flex-col items-start gap-3 md:items-end">
              <div className="inline-flex items-center gap-2 text-xs text-muted">
                <Lock className="h-3.5 w-3.5" />
                User-scoped data isolation
              </div>
              <Link to={isAuthenticated ? '/dashboard' : '/register'} className="btn-primary">
                Create free account
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-[1200px] flex-col items-start justify-between gap-4 px-4 py-8 text-xs text-muted sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <Logo to="/" />
          <p>Find the right job. Apply with intelligence.</p>
          <p>ApplyFlow · Phase 2 Web App</p>
        </div>
      </footer>
    </div>
  );
}
