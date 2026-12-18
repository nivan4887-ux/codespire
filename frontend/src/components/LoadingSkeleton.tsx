export function CardSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="card animate-pulse p-5">
          <div className="flex items-start gap-3.5">
            <div className="h-11 w-11 rounded-[12px] bg-subtle" />
            <div className="flex-1 space-y-2">
              <div className="h-4 w-2/3 rounded bg-subtle" />
              <div className="h-3 w-1/3 rounded bg-subtle" />
            </div>
            <div className="h-5 w-20 rounded-full bg-subtle" />
          </div>
          <div className="mt-4 flex gap-2">
            <div className="h-6 w-16 rounded-full bg-subtle" />
            <div className="h-6 w-20 rounded-full bg-subtle" />
            <div className="h-6 w-14 rounded-full bg-subtle" />
          </div>
          <div className="mt-5 flex items-center justify-between border-t border-line pt-4">
            <div className="h-3 w-24 rounded bg-subtle" />
            <div className="h-9 w-28 rounded-control bg-subtle" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function PageLoader() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <div className="flex flex-col items-center gap-3">
        <div className="h-7 w-7 animate-spin rounded-full border-2 border-line border-t-primary" />
        <p className="text-xs font-medium text-muted">Loading ApplyFlow...</p>
      </div>
    </div>
  );
}
