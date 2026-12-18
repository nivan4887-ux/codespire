import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Check, Eye, EyeOff } from 'lucide-react';
import { Logo } from '../components/Logo';
import { useAuth } from '../context/AuthContext';
import { ApiError } from '../services/api';

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (name.trim().length < 2) {
      setError('Please enter your full name (at least 2 characters).');
      return;
    }
    if (!email.trim() || !email.includes('@')) {
      setError('Please enter a valid email address.');
      return;
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }

    setSubmitting(true);
    try {
      await register(name.trim(), email.trim(), password);
      navigate('/onboarding', { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : 'Unable to create your account. Please try again.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen bg-canvas lg:grid-cols-12">
      {/* Editorial Side Panel */}
      <div className="hidden flex-col justify-between border-r border-line bg-surface p-10 lg:col-span-5 lg:flex">
        <Logo to="/" />
        <div className="max-w-sm">
          <h1 className="text-3xl font-light leading-tight tracking-[-0.025em] text-ink">
            Start matching with roles that actually fit.
          </h1>
          <ul className="mt-6 space-y-3 text-sm text-muted">
            {[
              'Upload a PDF or DOCX resume for skill extraction',
              'See transparent 0–100 match scores and skill gaps',
              'Approve each opportunity before preparing drafts',
            ].map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-muted">Find the right job. Apply with intelligence.</p>
      </div>

      {/* Form Panel */}
      <div className="flex flex-col items-center justify-center px-4 py-12 sm:px-6 lg:col-span-7">
        <div className="mb-8 lg:hidden">
          <Logo to="/" />
        </div>

        <div className="card w-full max-w-[440px] p-7 sm:p-8">
          <h2 className="text-2xl font-light tracking-[-0.02em] text-ink">Create account</h2>
          <p className="mt-1.5 text-sm text-muted">
            Set up your workspace in under two minutes.
          </p>

          {error && (
            <div
              role="alert"
              className="mt-5 rounded-control border border-danger/20 bg-danger-soft px-3.5 py-2.5 text-sm text-danger"
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="reg-name" className="label-text">
                Full name
              </label>
              <input
                id="reg-name"
                type="text"
                autoComplete="name"
                className="input-field"
                placeholder="Alex Morgan"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <div>
              <label htmlFor="reg-email" className="label-text">
                Email address
              </label>
              <input
                id="reg-email"
                type="email"
                autoComplete="email"
                className="input-field"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div>
              <label htmlFor="reg-password" className="label-text">
                Password
              </label>
              <div className="relative">
                <input
                  id="reg-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  className="input-field pr-10"
                  placeholder="At least 8 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted hover:text-ink"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button type="submit" disabled={submitting} className="btn-primary mt-2 w-full py-3">
              {submitting ? 'Creating account...' : 'Create account'}
              {!submitting && <ArrowRight className="h-4 w-4" />}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-muted">
            Already have an account?{' '}
            <Link to="/login" className="font-medium text-ink hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
