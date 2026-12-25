'use client';

import { usePathname } from 'next/navigation';

import { isDemo, isRecordedInterview } from '@/lib/demo';

/** On every page, so that nobody mistakes the demo's simulated feedback for a model's. */
export function DemoLabel() {
  const path = usePathname();
  if (!isDemo()) return null;

  return (
    <p className="pointer-events-none fixed bottom-3 right-3 z-[60] rounded-full bg-[#271f1b] px-3 py-1.5 text-xs font-bold text-white shadow-lg">
      {isRecordedInterview(path)
        ? 'Demo: feedback recorded from real AI. New retries are simulated'
        : 'Demo: simulated AI feedback'}
    </p>
  );
}
