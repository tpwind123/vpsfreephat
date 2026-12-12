"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Job } from "@/lib/types";

/** Poll a job until it finishes. */
export function useJob(initial: Job | null, onDone?: (j: Job) => void) {
  const [job, setJob] = useState<Job | null>(initial);
  useEffect(() => { setJob(initial); }, [initial]);
  useEffect(() => {
    if (!job || ["completed", "failed", "cancelled"].includes(job.status)) return;
    const t = setInterval(async () => {
      try {
        const j = await api.get<Job>(`/api/jobs/${job.id}`);
        setJob(j);
        if (["completed", "failed", "cancelled"].includes(j.status)) onDone?.(j);
      } catch {
        /* backend restarting; keep polling */
      }
    }, 1200);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.id, job?.status]);
  return [job, setJob] as const;
}
