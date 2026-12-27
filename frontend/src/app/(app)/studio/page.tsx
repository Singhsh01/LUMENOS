'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { useDeferredValue, useEffect, useRef, useState } from 'react';
import { Inspector } from '@/components/Inspector';
import { Mark } from '@/components/Mark';
import { PackageView } from '@/components/PackageView';
import { SuspendedCrystal } from '@/components/SuspendedCrystal';
import { Dialog, Origin, Problem } from '@/components/ui';
import { api, ApiError, file, thumb, usd, words, type Asset, type Generation, type Model, type Package, type Proposal, type Provider, type Route } from '@/lib/api';
import { useProject } from '@/lib/project';

type Params = Record<string, string | number | null>;
const OPEN = ['queued', 'running'];
const draftKey = (id: string) => `lumenos.draft.${id}`;

export default function Studio() {
  const project = useProject();
  const client = useQueryClient();
  const base = `/projects/${project.id}`;
  const [prompt, setPrompt] = useState('');
  const [picked, setPicked] = useState<string | null>(null);
  const [params, setParams] = useState<Params>({ aspect_ratio: '3:2' });
  const [mode, setMode] = useState('balanced');
  const [withContext, setWithContext] = useState(true);
  const [compareBare, setCompareBare] = useState(false);
  const [refs, setRefs] = useState<Asset[]>([]);
  const [parent, setParent] = useState<Generation | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [panel, setPanel] = useState<'package' | 'refs' | 'why' | null>(null);
  const [inspect, setInspect] = useState<Asset | null>(null);
  const [confirming, setConfirming] = useState<{ key: string; message: string } | null>(null);

  useEffect(() => { try { setPrompt(localStorage.getItem(draftKey(project.id)) ?? ''); } catch { /* private mode */ } }, [project.id]);
  const write = (text: string) => { setPrompt(text); try { localStorage.setItem(draftKey(project.id), text); } catch { /* private mode */ } };
  const settled = useDeferredValue(useDebounced(prompt.trim(), 350));

  const models = useQuery({ queryKey: ['models'], queryFn: () => api<Model[]>('/models'), staleTime: Infinity });
  const providers = useQuery({ queryKey: ['providers'], queryFn: () => api<Provider[]>('/providers') });
  const runs = useQuery({ queryKey: ['generations', project.id], queryFn: () => api<Generation[]>(`${base}/generations`) });
  const routes = useQuery({ queryKey: ['route', project.id, mode, refs.length], queryFn: () => api<Route[]>(`${base}/route`, { body: { mode, references: refs.length } }) });
  const compiled = useQuery({
    queryKey: ['compile', project.id, settled], enabled: withContext && !!settled, placeholderData: (old) => old,
    queryFn: () => api<Package>(`${base}/context/compile`, { body: { prompt: settled } }),
  });
  const analysis = useQuery({ queryKey: ['analyse', settled], enabled: !!settled, placeholderData: (old) => old, queryFn: () => api<{ missing: Record<string, string> }>('/prompts/analyse', { body: { prompt: settled } }) });

  const ready = new Set(providers.data?.filter((p) => p.configured).map((p) => p.id));
  const best = routes.data?.find((r) => r.eligible);
  const fallback = models.data?.find((m) => ready.has(m.provider));
  const id = picked ?? (best ? `${best.provider}/${best.model}` : fallback ? `${fallback.provider}/${fallback.id}` : null);
  const model = models.data?.find((m) => `${m.provider}/${m.id}` === id);
  const route = routes.data?.find((r) => `${r.provider}/${r.model}` === id);

  const ratio = model && !model.aspect_ratios.includes(String(params.aspect_ratio)) ? model.aspect_ratios[0] : params.aspect_ratio;
  const clean: Params = { aspect_ratio: ratio };
  if (model) for (const [name, spec] of Object.entries(model.params)) {
    const v = params[name];
    clean[name] = v == null || (spec.type === 'choice' && !spec.options!.includes(String(v))) ? spec.default : v;
  }
  const unit = model?.prices ? model.prices[model.price_param ? String(clean[model.price_param]) : 'any'] : null;
  const pair = compareBare && withContext;
  const cost = unit == null ? null : unit * (pair ? 2 : 1);

  const generate = useMutation({
    mutationFn: ({ key, approved }: { key: string; approved: boolean }) => api<Generation[]>(`${base}/generations`, {
      headers: { 'Idempotency-Key': key },
      body: { prompt, provider: model!.provider, model: model!.id, params: clean, reference_ids: refs.map((r) => r.id), context_mode: withContext ? 'assembled' : 'none', compare_bare: pair, parent_id: parent?.id ?? null, approved },
    }),
    onSuccess: (rows) => {
      setConfirming(null); setParent(null); setSelected(rows[0].id);
      client.setQueryData<Generation[]>(['generations', project.id], (old = []) => [...rows, ...old.filter((g) => !rows.some((r) => r.id === g.id))]);
    },
    onError: (e, { key }) => { if (e instanceof ApiError && e.code === 'approval_required') setConfirming({ key, message: e.message }); },
  });
  const canRun = !!prompt.trim() && !!model && ready.has(model.provider) && !generate.isPending && refs.length <= (model?.max_references ?? 0);
  const start = () => canRun && generate.mutate({ key: crypto.randomUUID(), approved: false });

  const current = runs.data?.find((g) => g.id === selected) ?? runs.data?.[0];
  const shown = current ? (current.group_id ? runs.data!.filter((g) => g.group_id === current.group_id).sort((a) => (a.context_mode === 'none' ? -1 : 1)) : [current]) : [];
  const conflicts = compiled.data?.conflicts.length ?? 0;
  const noKeys = providers.data && !providers.data.some((p) => p.configured && !p.is_fixture);

  return (
    <div className="grid xl:h-svh xl:grid-cols-[minmax(0,1fr)_25rem]">
      <h1 className="sr-only">Studio</h1>
      <section className="flex min-h-[70svh] min-w-0 flex-col xl:min-h-0" aria-label="Results">
        <div className="flex min-h-0 grow flex-col">
          {shown.length ? <Results runs={shown} project={project.id} onInspect={setInspect} onRevise={(g) => { setParent(g); write(g.prompt); setPicked(`${g.provider}/${g.model}`); setParams(g.params); }} onReference={(a) => setRefs((r) => (r.some((x) => x.id === a.id) ? r : [...r, a]))} />
            : runs.data && (
              <div className="relative flex grow flex-col">
                <SuspendedCrystal className="absolute inset-0" />
                <div aria-hidden className="absolute inset-x-0 bottom-0 h-1/2 bg-linear-to-t from-ink from-20% to-transparent" />
                <div className="relative mt-auto max-w-xl px-6 pb-8">
                  <p className="wide text-2xl font-medium">Nothing made yet</p>
                  <p className="mt-2">Describe an image. LUMENOS adds what this project already knows and shows you the full text before anything is sent.</p>
                </div>
              </div>
            )}
        </div>
        {!!runs.data?.length && (
          <ol className="flex shrink-0 gap-2 overflow-x-auto border-t border-line p-3" aria-label="Recent generations">
            {runs.data.map((g) => (
              <li key={g.id}>
                <button onClick={() => setSelected(g.id)} aria-current={shown.some((s) => s.id === g.id)} title={g.prompt} aria-label={`${g.prompt}, ${g.status}`}
                  className={`grid size-[4.5rem] place-items-center overflow-hidden rounded-sm bg-raised text-[13px] text-ash ${shown.some((s) => s.id === g.id) ? 'outline-2 outline-offset-1 outline-bone' : ''}`}>
                  {g.outputs[0] ? <img src={thumb(g.outputs[0].id)} alt="" className="size-full object-cover" /> : OPEN.includes(g.status) ? <Mark size={46} swinging /> : words(g.status)}
                </button>
              </li>
            ))}
          </ol>
        )}
      </section>

      <aside className="flex min-h-0 flex-col border-line bg-panel max-xl:order-first max-xl:border-b xl:border-l" aria-label="Request">
        <div className="min-h-0 grow space-y-6 overflow-y-auto p-5">
          {parent && (
            <p className="flex items-center justify-between gap-3 rounded-md bg-raised px-3 py-2">
              <span className="truncate">Revising “{parent.prompt}”</span><button className="btn btn-quiet py-0" onClick={() => setParent(null)}>Stop</button>
            </p>
          )}
          <div>
            <label htmlFor="prompt" className="font-semibold">What should it show?</label>
            <textarea id="prompt" rows={5} value={prompt} onChange={(e) => write(e.target.value)} maxLength={8000} placeholder="Mira beside the car, early morning"
              onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) start(); }} className="field mt-2 resize-y text-base leading-snug" />
            {!!settled && !!Object.keys(analysis.data?.missing ?? {}).length && (
              <p className="mt-1.5 text-sm text-ash">Not mentioned in the prompt: {Object.keys(analysis.data!.missing).join(', ')}</p>
            )}
          </div>

          <div>
            <label className="flex items-center gap-2.5 font-semibold"><input type="checkbox" className="size-4 accent-ice" checked={withContext} onChange={(e) => setWithContext(e.target.checked)} />Use project context</label>
            {withContext && (
              <>
                {compiled.data && settled ? (
                  <button onClick={() => setPanel('package')} className="mt-2 block w-full rounded-md border-l-2 border-ice bg-ink px-3.5 py-2.5 text-left hover:bg-raised">
                    {compiled.data.included.length} of {compiled.data.included.length + compiled.data.excluded.length} items, about {compiled.data.tokens.context} tokens
                    {conflicts > 0 && <span className="block text-alert">{conflicts} {conflicts === 1 ? 'conflict' : 'conflicts'} found</span>}
                    <span className="block text-ice">Read what will be sent</span>
                  </button>
                ) : <p className="mt-1 text-sm text-ash">Write a prompt to see which items it draws on.</p>}
                <Problem error={compiled.error} />
                <label className="mt-3 flex items-center gap-2.5"><input type="checkbox" className="size-4 accent-ice" checked={compareBare} onChange={(e) => setCompareBare(e.target.checked)} />Also run the bare prompt, to compare</label>
              </>
            )}
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="model" className="font-semibold">Model</label>
              <label className="flex items-center gap-2 text-sm text-ash">Suggest by
                <select className="field w-auto py-1" value={mode} onChange={(e) => { setMode(e.target.value); setPicked(null); }}>
                  {['balanced', 'quality', 'cost', 'speed'].map((m) => <option key={m}>{m}</option>)}
                </select>
              </label>
            </div>
            <select id="model" className="field mt-2" value={id ?? ''} onChange={(e) => setPicked(e.target.value)}>
              {!id && <option value="">Add a provider key first</option>}
              {providers.data?.map((p) => (
                <optgroup key={p.id} label={p.configured ? p.name : `${p.name}, no key yet`}>
                  {models.data?.filter((m) => m.provider === p.id).map((m) => <option key={m.id} value={`${m.provider}/${m.id}`} disabled={!p.configured}>{m.name}</option>)}
                </optgroup>
              ))}
            </select>
            {noKeys && <p className="mt-2 text-sm text-ash">No AI provider is connected. <Link href="/models" className="text-amber underline underline-offset-2">Add a key under Models</Link></p>}
            {route && !model?.is_fixture && <button onClick={() => setPanel('why')} className="mt-2 text-sm text-ice underline underline-offset-2">{!picked && best ? 'Why this one?' : 'How it ranks'}</button>}
            {model?.is_fixture && <p className="mt-2 text-sm text-alert">Draws a labelled test card. This is not AI output.</p>}
          </div>

          {model && (
            <div className="grid grid-cols-2 gap-3">
              <label>Shape<select className="field mt-1" value={String(ratio)} onChange={(e) => setParams({ ...params, aspect_ratio: e.target.value })}>{model.aspect_ratios.map((r) => <option key={r}>{r}</option>)}</select></label>
              {Object.entries(model.params).map(([name, spec]) => (
                <label key={name} className="capitalize">{words(name)}
                  {spec.type === 'choice'
                    ? <select className="field mt-1 normal-case" value={String(clean[name])} onChange={(e) => setParams({ ...params, [name]: e.target.value })}>{spec.options!.map((o) => <option key={o}>{o}</option>)}</select>
                    : <input className="field mt-1" type="number" min={spec.min} max={spec.max} placeholder="Random" value={clean[name] ?? ''} onChange={(e) => setParams({ ...params, [name]: e.target.value === '' ? null : Math.trunc(Number(e.target.value)) })} />}
                </label>
              ))}
            </div>
          )}

          <div>
            <div className="flex items-center justify-between"><span className="font-semibold">Reference images</span><button className="btn btn-quiet py-1" onClick={() => setPanel('refs')}>Choose</button></div>
            {refs.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {refs.map((r) => <button key={r.id} onClick={() => setRefs(refs.filter((x) => x.id !== r.id))} aria-label={`Remove ${r.title}`} title="Remove"><img src={thumb(r.id)} alt="" className="size-16 rounded-sm object-cover hover:opacity-50" /></button>)}
              </div>
            )}
            {model && refs.length > model.max_references && <p className="mt-1 text-sm text-alert">{model.name} takes at most {model.max_references}.</p>}
          </div>
        </div>
        <div className="shrink-0 border-t border-line p-5">
          <div className="mb-3 flex justify-between gap-3"><span className="text-ash">Estimated cost</span><span className="tabular-nums">{model ? usd(cost) : 'Choose a model'}</span></div>
          <button className="btn btn-main w-full py-2.5 text-base" disabled={!canRun} onClick={start}>{generate.isPending ? 'Sending' : pair ? 'Generate both' : 'Generate'}</button>
          {!confirming && <div className="mt-3"><Problem error={generate.error} /></div>}
        </div>
      </aside>

      {panel === 'package' && compiled.data && <Dialog title="What the model will receive" onClose={() => setPanel(null)} wide><PackageView data={compiled.data} /></Dialog>}
      {panel === 'why' && routes.data && <Dialog title="How the models rank" onClose={() => setPanel(null)} wide><Ranking routes={routes.data} mode={mode} onPick={(r) => { setPicked(`${r.provider}/${r.model}`); setPanel(null); }} /></Dialog>}
      {panel === 'refs' && <References base={base} chosen={refs} max={model?.max_references ?? 0} onChange={setRefs} onClose={() => setPanel(null)} />}
      {inspect && <Inspector asset={inspect} onClose={() => setInspect(null)} />}
      {confirming && (
        <Dialog title="Approve this cost?" onClose={() => setConfirming(null)}>
          <p>{confirming.message.replace(' Approve it to continue.', '')} Your provider bills you directly.</p>
          <div className="mt-5 flex gap-3">
            <button className="btn btn-main" disabled={generate.isPending} onClick={() => generate.mutate({ key: confirming.key, approved: true })}>Approve and generate</button>
            <button className="btn" onClick={() => setConfirming(null)}>Not now</button>
          </div>
        </Dialog>
      )}
    </div>
  );
}

function useDebounced<T>(value: T, ms: number) {
  const [v, set] = useState(value);
  useEffect(() => { const t = setTimeout(() => set(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

function Results({ runs, project, onInspect, onRevise, onReference }: { runs: Generation[]; project: string; onInspect: (a: Asset) => void; onRevise: (g: Generation) => void; onReference: (a: Asset) => void }) {
  const client = useQueryClient();
  const cancel = useMutation({ mutationFn: (id: string) => api(`/generations/${id}/cancel`, { method: 'POST' }), onSettled: () => client.invalidateQueries({ queryKey: ['generations', project] }) });
  return (
    <div className={`grid min-h-0 grow gap-px ${runs.length > 1 ? 'md:grid-cols-2' : ''}`}>
      {runs.map((g) => (
        <article key={g.id} className="flex min-h-0 min-w-0 flex-col p-4">
          {runs.length > 1 && <h2 className={`mb-2 font-semibold ${g.context_mode === 'none' ? 'text-amber' : 'text-ice'}`}>{g.context_mode === 'none' ? 'Bare prompt' : 'With project context'}</h2>}
          {OPEN.includes(g.status) ? (
            <div className="flex grow flex-col items-center" role="status">
              <Mark size={260} cord={130} swinging />
              <p className="mt-8 text-lg">{g.cancel_requested ? 'Stopping' : g.status === 'queued' && !g.started_at ? 'Waiting for a free slot' : `${g.model} is working`}</p>
              {g.error_message && <p className="mt-1 max-w-sm text-center text-ash">{g.error_message}</p>}
              {!g.cancel_requested && <button className="btn mt-4" onClick={() => cancel.mutate(g.id)}>Cancel</button>}
              <Problem error={cancel.error} />
            </div>
          ) : g.outputs.length ? g.outputs.map((a) => (
            <div key={a.id} className="flex min-h-0 grow flex-col">
              <button onClick={() => onInspect(a)} className="relative grid min-h-64 grow place-items-center xl:min-h-0" aria-label={`Inspect ${a.title}`}>
                <img src={file(a.id)} alt={a.title} className="max-h-full max-w-full object-contain xl:absolute xl:inset-0 xl:m-auto" />
              </button>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Origin origin={a.origin} />
                <span className="mr-auto min-w-0 truncate text-ash">{g.model}</span>
                <button className="btn btn-quiet" onClick={() => onReference(a)}>Reference</button>
                <button className="btn btn-quiet" onClick={() => onRevise(g)}>Revise</button>
                <button className="btn btn-quiet" onClick={() => onInspect(a)}>Inspect</button>
              </div>
              <Feedback asset={a} key={a.id} />
            </div>
          )) : (
            <div className="grid grow place-content-center gap-3 text-center">
              <p className="wide text-xl font-medium">{g.status === 'interrupted' ? 'Interrupted' : g.status === 'cancelled' ? 'Cancelled' : g.status === 'succeeded' ? 'The image was deleted' : 'This one failed'}</p>
              <p className="max-w-md text-ash">{g.error_message}</p>
              <div><button className="btn" onClick={() => onRevise(g)}>Load this request again</button></div>
            </div>
          )}
        </article>
      ))}
    </div>
  );
}

const ASPECTS = ['overall', 'composition', 'lighting', 'palette', 'style', 'atmosphere', 'materials', 'character', 'brand'];

function Feedback({ asset }: { asset: Asset }) {
  const client = useQueryClient();
  const [verdict, setVerdict] = useState<'accept' | 'reject' | null>(null);
  const send = useMutation({
    mutationFn: (body: object) => api<{ proposal: Proposal | null }>(`/assets/${asset.id}/feedback`, { body }),
    onSuccess: () => { setVerdict(null); client.invalidateQueries({ queryKey: ['memory'] }); client.invalidateQueries({ queryKey: ['route'] }); },
  });
  if (send.isSuccess && !verdict) return (
    <p className="mt-2 text-ash" role="status">Noted.{send.data.proposal && <> LUMENOS suggests remembering “{send.data.proposal.text}” <Link href="/memory" className="text-amber underline underline-offset-2">Review it</Link></>}</p>
  );
  if (!verdict) return (
    <div className="mt-2 flex items-center gap-2"><span className="text-ash">Does it work?</span>
      <button className="btn py-1" onClick={() => setVerdict('accept')}>Yes</button><button className="btn py-1" onClick={() => setVerdict('reject')}>No</button>
    </div>
  );
  return (
    <form className="mt-2 flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); send.mutate({ verdict, aspect: f.get('aspect'), note: f.get('note') }); }}>
      <label>{verdict === 'accept' ? 'What works?' : 'What is wrong?'} <select name="aspect" className="field w-auto py-1">{ASPECTS.map((a) => <option key={a}>{a}</option>)}</select></label>
      <input name="note" aria-label="Note" maxLength={500} placeholder={verdict === 'accept' ? 'low side light' : 'too crowded'} className="field min-w-32 flex-1 py-1" />
      <button className="btn py-1" disabled={send.isPending}>Save</button><button type="button" className="btn btn-quiet py-1" onClick={() => setVerdict(null)}>Back</button>
      <Problem error={send.error} />
    </form>
  );
}

function Ranking({ routes, mode, onPick }: { routes: Route[]; mode: string; onPick: (r: Route) => void }) {
  return (
    <>
      <p className="text-ash">Ranked for <b className="font-semibold text-bone">{mode}</b>. Quality comes only from your own ratings, and speed only from your own runs. LUMENOS never switches models by itself.</p>
      <ol className="mt-4 divide-y divide-line">
        {routes.filter((r) => r.provider !== 'fixture').map((r) => (
          <li key={`${r.provider}/${r.model}`} className="grid items-center gap-x-6 gap-y-1 py-3 sm:grid-cols-[3rem_12rem_1fr_auto]">
            <span className={`text-lg tabular-nums ${r.eligible ? '' : 'text-ash'}`}>{r.score.toFixed(2)}</span><span className="font-medium">{r.name}</span>
            <span className="text-ash">{(r.blockers.length ? r.blockers : r.reasons).join(' ')}</span>
            {r.eligible && <button className="btn py-1" onClick={() => onPick(r)}>Use</button>}
          </li>
        ))}
      </ol>
    </>
  );
}

function References({ base, chosen, max, onChange, onClose }: { base: string; chosen: Asset[]; max: number; onChange: (a: Asset[]) => void; onClose: () => void }) {
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const assets = useQuery({ queryKey: ['assets', base, ''], queryFn: () => api<Asset[]>(`${base}/assets`) });
  const upload = useMutation({
    mutationFn: (f: File) => { const d = new FormData(); d.append('file', f); return api<Asset>(`${base}/assets`, { body: d }); },
    onSuccess: (a) => { onChange([...chosen, a]); client.invalidateQueries({ queryKey: ['assets'] }); },
  });
  return (
    <Dialog title="Reference images" onClose={onClose} wide>
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn" onClick={() => input.current?.click()} disabled={upload.isPending}>{upload.isPending ? 'Importing' : 'Import from this computer'}</button>
        <span className="text-ash">PNG, JPEG or WebP, up to 20 MB. {max ? `This model takes up to ${max}.` : ''}</span>
        <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ''; }} />
      </div>
      <Problem error={upload.error ?? assets.error} />
      <div className="mt-5 grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-3">
        {assets.data?.map((a) => {
          const on = chosen.some((c) => c.id === a.id);
          return <button key={a.id} aria-pressed={on} aria-label={a.title} onClick={() => onChange(on ? chosen.filter((c) => c.id !== a.id) : [...chosen, a])} className={`overflow-hidden rounded-sm ${on ? 'outline-3 outline-offset-2 outline-amber' : ''}`}><img src={thumb(a.id)} alt="" className="aspect-square w-full object-cover" /></button>;
        })}
      </div>
      {assets.data?.length === 0 && <p className="text-ash">This project has no images yet.</p>}
    </Dialog>
  );
}
