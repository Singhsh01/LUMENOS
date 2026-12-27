'use client';

import { useEffect, useRef } from 'react';
import type { Asset } from '@/lib/api';

export function Dialog({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => e.target === ref.current && ref.current?.close()} aria-label={title}
      className={`m-auto max-h-[92svh] w-[calc(100%-2rem)] overflow-auto rounded-md border border-line bg-panel text-bone backdrop:bg-black/70 ${wide ? 'max-w-6xl' : 'max-w-lg'}`}>
      <div className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-line bg-panel px-5 py-3">
        <h2 className="wide truncate text-lg font-medium">{title}</h2>
        <button className="btn btn-quiet" onClick={() => ref.current?.close()}>Close</button>
      </div>
      <div className="p-5">{children}</div>
    </dialog>
  );
}

export const Problem = ({ error }: { error: unknown }) => (error ? <p role="alert" className="text-alert">{(error as Error).message}</p> : null);

export function Page({ title, intro, action, children }: { title: string; intro: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-[1240px] px-5 py-8 md:px-10 md:py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="wide text-3xl font-medium tracking-[-0.01em]">{title}</h1>
          <p className="mt-2 max-w-2xl text-ash">{intro}</p>
        </div>
        {action}
      </div>
      <div className="mt-8">{children}</div>
    </div>
  );
}

const ORIGIN = { generated: ['Generated', 'bg-ice text-ink'], imported: ['Imported', 'bg-raised text-bone border border-line'], fixture: ['Test fixture', 'bg-alert text-ink'] } as const;

/** Where an image came from is always written on it, never implied by colour alone. */
export const Origin = ({ origin }: { origin: Asset['origin'] }) => (
  <span className={`rounded-sm px-1.5 py-0.5 text-[13px] font-medium ${ORIGIN[origin][1]}`}>{ORIGIN[origin][0]}</span>
);
