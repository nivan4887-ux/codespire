import { useCallback, useEffect, useState } from 'react';

function readSaved(userId: string | undefined): string[] {
  if (!userId) return [];
  try {
    const raw = localStorage.getItem(`applyflow_saved_jobs_${userId}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : [];
  } catch {
    return [];
  }
}

export function useSavedJobs(userId: string | undefined) {
  const [savedIds, setSavedIds] = useState<string[]>(() => readSaved(userId));

  useEffect(() => {
    setSavedIds(readSaved(userId));
  }, [userId]);

  const toggleSaved = useCallback(
    (jobId: string): boolean => {
      if (!userId) return false;
      let added = false;
      setSavedIds((prev) => {
        const exists = prev.includes(jobId);
        const next = exists ? prev.filter((id) => id !== jobId) : [...prev, jobId];
        added = !exists;
        try {
          localStorage.setItem(`applyflow_saved_jobs_${userId}`, JSON.stringify(next));
        } catch {
          // ignore storage error
        }
        return next;
      });
      return added;
    },
    [userId],
  );

  const isSaved = useCallback((jobId: string) => savedIds.includes(jobId), [savedIds]);

  return { savedIds, isSaved, toggleSaved };
}
