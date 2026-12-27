'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Page, Problem } from '@/components/ui';
import { api, usd, words, type Model, type Provider } from '@/lib/api';

const STATUS: Record<string, string> = { missing: 'No key', valid: 'Connected', unverified: 'Saved, not confirmed', ready: 'Ready' };

export default function Models() {
  const providers = useQuery({ queryKey: ['providers'], queryFn: () => api<Provider[]>('/providers') });
  const models = useQuery({ queryKey: ['models'], queryFn: () => api<Model[]>('/models'), staleTime: Infinity });
  return (
    <Page title="Models" intro="Connect a provider with your own key. Keys are checked, encrypted on this server and never shown again. Your provider bills you directly.">
      <Problem error={providers.error ?? models.error} />
      {providers.data?.map((p) => (
        <section key={p.id} className="border-t border-line py-7">
          <div className="grid gap-6 lg:grid-cols-[17rem_1fr] lg:gap-12">
            <div>
              <h2 className="wide text-xl font-medium">{p.name}</h2>
              <p className={p.status === 'valid' || p.status === 'ready' ? 'text-ice' : 'text-ash'}>{STATUS[p.status] ?? p.status}{p.hint && `, ends in ${p.hint}`}</p>
              {p.needs_key && <KeyForm provider={p} />}
            </div>
            <ul className="divide-y divide-line">
              {models.data?.filter((m) => m.provider === p.id).map((m) => {
                const prices = m.prices ? Object.entries(m.prices) : null;
                return (
                  <li key={m.id} className="py-3 first:pt-0">
                    <div className="flex flex-wrap items-baseline justify-between gap-x-6">
                      <h3 className="text-lg font-medium">{m.name}</h3>
                      <span className="tabular-nums">{prices ? (prices.length > 1 ? prices.map(([k, v]) => `${k} ${usd(v)}`).join('  ·  ') : `${usd(prices[0][1])} an image`) : 'Price not verified'}</span>
                    </div>
                    <p className="text-ash">{m.summary}. {m.aspect_ratios.length} shapes, up to {m.max_references} references{Object.keys(m.params).length > 0 && `, ${Object.keys(m.params).map(words).join(', ')}`}.</p>
                    <p className="mt-1 text-sm text-ash">{m.limits.join(' ')} {m.price_source.startsWith('http') && <a className="underline underline-offset-2" href={m.price_source} target="_blank" rel="noreferrer">{prices ? 'Prices checked' : 'Not on the pricing page when checked'} {m.price_checked}</a>}</p>
                  </li>
                );
              })}
            </ul>
          </div>
        </section>
      ))}
    </Page>
  );
}

function KeyForm({ provider: p }: { provider: Provider }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const done = () => { client.invalidateQueries({ queryKey: ['providers'] }); client.invalidateQueries({ queryKey: ['route'] }); };
  const save = useMutation({ mutationFn: (key: string) => api<{ message: string }>(`/providers/${p.id}/key`, { method: 'PUT', body: { key } }), onSuccess: () => { setOpen(false); done(); } });
  const remove = useMutation({ mutationFn: () => api(`/providers/${p.id}/key`, { method: 'DELETE' }), onSuccess: () => { save.reset(); done(); } });
  return (
    <div className="mt-3">
      {open ? (
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); save.mutate(String(new FormData(e.currentTarget).get('key'))); }}>
          <label className="block">API key<input name="key" type="password" autoComplete="off" required minLength={8} className="field mt-1" autoFocus /></label>
          <div className="flex gap-2"><button className="btn btn-main" disabled={save.isPending}>{save.isPending ? 'Checking' : 'Check and save'}</button><button type="button" className="btn btn-quiet" onClick={() => setOpen(false)}>Cancel</button></div>
        </form>
      ) : (
        <div className="flex gap-2"><button className="btn" onClick={() => setOpen(true)}>{p.configured ? 'Replace key' : 'Add key'}</button>
          {p.configured ? <button className="btn btn-quiet" onClick={() => remove.mutate()}>Remove</button> : <a className="btn btn-quiet" href={p.key_url} target="_blank" rel="noreferrer">Get one</a>}</div>
      )}
      {save.data && !open && <p className="mt-2 text-sm text-ash" role="status">{save.data.message}</p>}
      <Problem error={save.error ?? remove.error} />
    </div>
  );
}
