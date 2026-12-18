import { getCompanyInitials } from '../utils/format';

interface CompanyAvatarProps {
  company: string;
  size?: 'sm' | 'md' | 'lg';
}

export function CompanyAvatar({ company, size = 'md' }: CompanyAvatarProps) {
  const sizeClass =
    size === 'sm'
      ? 'h-9 w-9 text-xs rounded-[10px]'
      : size === 'lg'
        ? 'h-14 w-14 text-base rounded-[14px]'
        : 'h-11 w-11 text-sm rounded-[12px]';

  return (
    <div
      className={`flex shrink-0 items-center justify-center border border-line bg-subtle font-semibold tracking-tight text-ink ${sizeClass}`}
      aria-hidden="true"
    >
      {getCompanyInitials(company)}
    </div>
  );
}
