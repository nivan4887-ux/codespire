import { Link } from 'react-router-dom';

interface LogoProps {
  to?: string;
  compact?: boolean;
}

export function Logo({ to = '/', compact = false }: LogoProps) {
  const content = (
    <span className="inline-flex items-center gap-2.5">
      <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-primary text-white">
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M5 17L10.5 7L14.5 14L19 6"
            stroke="currentColor"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="19" cy="6" r="2" fill="currentColor" />
        </svg>
      </span>
      {!compact && (
        <span className="text-[16px] font-semibold tracking-[-0.02em] text-ink">
          ApplyFlow
        </span>
      )}
    </span>
  );

  return (
    <Link to={to} className="inline-flex items-center focus-visible:rounded-lg">
      {content}
    </Link>
  );
}
