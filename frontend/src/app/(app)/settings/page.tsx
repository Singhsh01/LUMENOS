'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Page, Problem } from '@/components/ui';
import { api } from '@/lib/api';
import { useProjects } from '@/lib/project';

type Token = { id: string; name: string; scopes: string[]; project_ids: string[]; created_at: string; last_used_at: string | null };
const SCOPES = [['read', 'Read projects, context and images'], ['write', 'Change context and import images'], ['generate', 'Start generations, up to each project’s approval limit']];

export default function Settings() {
  const client = useQueryClient();
  const { project, projects, refresh } = useProjects();
  const me = useQuery({ queryKey: ['me'], queryFn: () => api<{ name: string; email: string }>('/me') });
  const tokens = useQuery({ queryKey: ['tokens'], queryFn: () => api<Token[]>('/tokens') });
  const [made, setMade] = useState<string | null>(null);
  const reload = () => client.invalidateQueries({ queryKey: ['tokens'] });
  const create = useMutation({ mutationFn: (body: object) => api<{ token: string }>('/tokens', { body }), onSuccess: (r) => { setMade(r.token); reload(); } });
  const revoke = useMutation({ mutationFn: (id: string) => api(`/tokens/${id}`, { method: 'DELETE' }), onSuccess: reload });
  const removeProject = useMutation({ mutationFn: () => api(`/projects/${project!.id}`, { method: 'DELETE' }), onSuccess: refresh });
  const signOut = useMutation({ mutationFn: () => api('/auth/logout', { method: 'POST' }), onSuccess: () => window.location.assign('/') });
  const config = JSON.stringify({ mcpServers: { lumenos: { command: 'lumenos-mcp', env: { LUMENOS_API_TOKEN: made ?? 'your token' } } } }, null, 2);

  return (
    <Page title="Settings" intro={me.data ? `Signed in as ${me.data.name}, ${me.data.email}` : ''} action={<button className="btn" onClick={() => signOut.mutate()}>Sign out</button>}>
      <Problem error={tokens.error ?? create.error ?? revoke.error ?? removeProject.error} />
      <div className="grid gap-12 lg:grid-cols-2">
        <section>
          <h2 className="wide text-xl font-medium">Access for agents and scripts</h2>
          <p className="mt-1 text-ash">A token lets an MCP client, the Python SDK or your own code use LUMENOS as you, within the limits you set here.</p>
          <form className="mt-5 space-y-4" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); const only = String(f.get('project')); create.mutate({ name: f.get('name'), scopes: f.getAll('scope'), project_ids: only ? [only] : [] }); }}>
            <label className="block">Name<input name="name" required maxLength={120} placeholder="Claude on my laptop" className="field mt-1" /></label>
            <label className="block">Projects<select name="project" className="field mt-1" defaultValue={project?.id ?? ''}><option value="">All projects</option>{projects.map((p) => <option key={p.id} value={p.id}>Only {p.name}</option>)}</select></label>
            <fieldset><legend>It may</legend>{SCOPES.map(([s, text]) => <label key={s} className="mt-1.5 flex items-center gap-2.5"><input type="checkbox" name="scope" value={s} defaultChecked={s === 'read'} className="size-4 accent-amber" />{text}</label>)}</fieldset>
            <button className="btn btn-main" disabled={create.isPending}>Create token</button>
          </form>
          <ul className="mt-6">{tokens.data?.map((t) => (
            <li key={t.id} className="flex items-center justify-between gap-4 border-t border-line py-3"><span>{t.name}<span className="block text-ash">{t.scopes.join(', ')}. {t.last_used_at ? `Last used ${new Date(t.last_used_at).toLocaleDateString()}` : 'Never used'}</span></span><button className="btn py-1" onClick={() => revoke.mutate(t.id)}>Revoke</button></li>
          ))}</ul>
        </section>
        <section className="min-w-0">
          <h2 className="wide text-xl font-medium">Connect an MCP client</h2>
          {made && <div className="mt-3 rounded-md border-l-2 border-amber bg-panel p-4"><p>Copy this token now. It is not shown again.</p><code className="mt-2 block font-mono text-[13px] break-all select-all">{made}</code></div>}
          <p className="mt-3 text-ash">Add this to your client’s configuration. Use the full path to <code className="font-mono text-[13px]">lumenos-mcp</code> if it is not on your PATH.</p>
          <pre className="mt-3 overflow-x-auto rounded-md bg-panel p-4 font-mono text-[13px] leading-relaxed">{config}</pre>
          <p className="mt-3 text-ash">The REST API is documented at <code className="font-mono text-[13px]">/docs</code> on the backend port.</p>
          {project && <div className="mt-12"><h2 className="wide text-xl font-medium">Delete {project.name}</h2><p className="mt-1 text-ash">Removes its context, memory and images from this server. Export it from the library first if you may need it.</p>
            <button className="btn mt-3 !text-alert" disabled={removeProject.isPending} onClick={() => confirm(`Delete ${project.name} and everything in it? This cannot be undone.`) && removeProject.mutate()}>Delete project</button></div>}
        </section>
      </div>
    </Page>
  );
}
