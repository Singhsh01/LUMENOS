'use client';

import { QueryClient, QueryClientProvider, useIsMutating, useQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useState } from 'react';
import { api, ApiError, type Generation, type Project } from '@/lib/api';
import { ProjectProvider, useProjects } from '@/lib/project';
import { Mark, Wordmark } from './Mark';
import { SuspendedCrystal } from './SuspendedCrystal';
import { Dialog, Problem } from './ui';

const NAV = [['studio', 'Studio'], ['context', 'Context'], ['memory', 'Memory'], ['library', 'Library'], ['models', 'Models'], ['usage', 'Usage'], ['settings', 'Settings']];

export function Shell({ children }: { children: React.ReactNode }) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: { queries: { staleTime: 5_000, retry: (n, e) => n < 1 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } },
  }));
  return <QueryClientProvider client={client}><Gate>{children}</Gate></QueryClientProvider>;
}

const Waiting = () => <div className="grid min-h-svh justify-center"><Mark size={150} cord={90} swinging /><span className="sr-only">Loading</span></div>;

function Gate({ children }: { children: React.ReactNode }) {
  const { data, error } = useQuery({ queryKey: ['me'], queryFn: () => api<{ name: string }>('/me') });
  if (error instanceof ApiError && error.status === 401) {
    if (typeof window !== 'undefined') window.location.assign('/login');
    return <Waiting />;
  }
  if (error) return <main className="grid min-h-svh place-content-center gap-4 p-6"><Problem error={error} /><button className="btn" onClick={() => location.reload()}>Try again</button></main>;
  if (!data) return <Waiting />;
  return <ProjectProvider fallback={<Waiting />}><Frame>{children}</Frame></ProjectProvider>;
}

function Frame({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { project, projects, select } = useProjects();
  const [adding, setAdding] = useState(false);
  const { data: runs } = useQuery({
    queryKey: ['generations', project?.id], enabled: !!project, queryFn: () => api<Generation[]>(`/projects/${project!.id}/generations`),
    refetchInterval: (q) => (q.state.data?.some((g) => ['queued', 'running'].includes(g.status)) ? 1200 : false),
  });
  const busy = !!useIsMutating() || !!runs?.some((g) => ['queued', 'running'].includes(g.status));

  return (
    <div className="min-h-svh lg:grid lg:grid-cols-[13.5rem_minmax(0,1fr)]">
      <aside className="z-20 flex border-line bg-panel max-lg:sticky max-lg:top-0 max-lg:items-center max-lg:gap-3 max-lg:border-b max-lg:px-3 lg:sticky lg:top-0 lg:h-svh lg:flex-col lg:border-r lg:px-4 lg:pb-4">
        <Link href="/" aria-label="LUMENOS front page" className="flex gap-3 lg:pl-1">
          <span className="max-lg:hidden"><Mark size={92} cord={30} swinging={busy} /></span>
          <span className="lg:mt-[3.1rem]"><span className="lg:hidden"><Mark size={40} cord={8} swinging={busy} /></span><Wordmark className="text-[15px] max-lg:hidden" /></span>
        </Link>
        <div className="max-lg:w-32 max-lg:shrink-0 lg:mt-6">
          <label className="sr-only" htmlFor="project">Project</label>
          <select id="project" className="field text-[15px]" value={project?.id ?? ''}
            onChange={(e) => (e.target.value === '+' ? setAdding(true) : select(e.target.value))}>
            {!project && <option value="">No project yet</option>}
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            <option value="+">New project…</option>
          </select>
        </div>
        <nav className="flex min-w-0 gap-0.5 max-lg:flex-1 max-lg:overflow-x-auto max-lg:py-2 lg:mt-5 lg:flex-col" aria-label="Workspaces">
          {NAV.map(([href, label]) => {
            const on = path.startsWith(`/${href}`);
            return (
              <Link key={href} href={`/${href}`} aria-current={on ? 'page' : undefined}
                className={`rounded-md px-3 py-1.5 whitespace-nowrap ${on ? 'bg-raised font-medium text-bone' : 'text-ash hover:text-bone'}`}>{label}</Link>
            );
          })}
        </nav>
        <p className="mt-auto text-sm text-ash max-lg:hidden" aria-live="polite">{busy ? 'Working' : ''}</p>
      </aside>
      <main className="min-w-0">{project ? <div key={project.id} className="contents">{children}</div> : path.startsWith('/settings') ? null : <FirstProject onCreate={() => setAdding(true)} />}</main>
      {adding && <NewProject onClose={() => setAdding(false)} />}
    </div>
  );
}

function useOpen() {
  const { select, refresh } = useProjects();
  return async (make: () => Promise<Project>) => { const p = await make(); await refresh(); select(p.id); };
}

function FirstProject({ onCreate }: { onCreate: () => void }) {
  const open = useOpen();
  const [error, setError] = useState<unknown>(null);
  return (
    <div className="relative flex min-h-[calc(100svh-3.5rem)] flex-col lg:min-h-svh">
      <SuspendedCrystal className="absolute inset-x-0 top-0 h-[62svh] lg:h-full" />
      <div aria-hidden className="absolute inset-x-0 bottom-0 h-3/5 bg-linear-to-t from-ink from-35% to-transparent" />
      <div className="relative mt-auto max-w-2xl px-6 pb-10 md:px-10">
      <h1 className="wide text-4xl leading-tight font-medium">Start with a project, not a prompt</h1>
      <p className="mt-4 text-lg">A project holds the brief, the brand, the characters and the rules. Every image you make in it draws on them, and your feedback improves the next one.</p>
      <div className="mt-8 flex flex-wrap gap-3">
        <button className="btn btn-main px-5 py-2.5" onClick={() => open(() => api('/projects/demo', { method: 'POST' })).catch(setError)}>Open the example project</button>
        <button className="btn px-5 py-2.5" onClick={onCreate}>Create an empty project</button>
      </div>
      <p className="mt-4 text-ash">The example is a written campaign for a fictional car. It contains no images.</p>
      <Problem error={error} />
      </div>
    </div>
  );
}

function NewProject({ onClose }: { onClose: () => void }) {
  const open = useOpen();
  const [error, setError] = useState<unknown>(null);
  return (
    <Dialog title="New project" onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const budget = String(f.get('budget') ?? '');
        open(() => api('/projects', { body: { name: f.get('name'), description: f.get('description'), budget_usd: budget ? Number(budget) : null } })).then(onClose, setError);
      }}>
        <label className="block">Name<input name="name" required maxLength={160} className="field mt-1" autoFocus /></label>
        <label className="block">What is it for?<textarea name="description" rows={2} className="field mt-1" /></label>
        <label className="block">Budget in US dollars, optional
          <input name="budget" type="number" min="0" step="0.01" className="field mt-1" />
          <span className="mt-1 block text-sm text-ash">Generations stop when the estimates reach this amount.</span>
        </label>
        <Problem error={error} />
        <button className="btn btn-main">Create project</button>
      </form>
    </Dialog>
  );
}
