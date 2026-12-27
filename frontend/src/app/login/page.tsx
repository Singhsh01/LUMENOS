'use client';

import Link from 'next/link';
import { useState } from 'react';
import { Mark, Wordmark } from '@/components/Mark';
import { api } from '@/lib/api';

export default function Login() {
  const [create, setCreate] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api(`/auth/${create ? 'register' : 'login'}`, { body: Object.fromEntries(new FormData(e.currentTarget)) });
      window.location.assign('/studio');
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-svh lg:grid-cols-[1fr_1.1fr]">
      <div className="flex flex-col px-6 pb-10 md:px-16">
        <Mark size={110} cord={44} swinging={busy} />
        <div className="my-auto w-full max-w-sm py-10">
          <Link href="/" className="text-lg"><Wordmark /></Link>
          <h1 className="wide mt-6 text-3xl font-medium">{create ? 'Create your account' : 'Sign in'}</h1>
          <form onSubmit={submit} className="mt-6 space-y-4">
            {create && <label className="block">Name<input name="name" required maxLength={120} autoComplete="name" className="field mt-1" /></label>}
            <label className="block">Email<input name="email" type="email" required autoComplete="email" className="field mt-1" /></label>
            <label className="block">Password
              <input name="password" type="password" required minLength={create ? 10 : 1} autoComplete={create ? 'new-password' : 'current-password'} className="field mt-1" />
              {create && <span className="mt-1 block text-sm text-ash">At least 10 characters</span>}
            </label>
            {error && <p role="alert" className="text-alert">{error}</p>}
            <button className="btn btn-main w-full py-2.5" disabled={busy}>{create ? 'Create account' : 'Sign in'}</button>
          </form>
          <button className="btn btn-quiet mt-4 -ml-2" onClick={() => { setCreate(!create); setError(''); }}>
            {create ? 'I already have an account' : 'Create an account on this server'}
          </button>
        </div>
      </div>
      <img src="/hero/poster.webp" alt="" className="hidden h-svh w-full object-cover lg:sticky lg:top-0 lg:block" />
    </main>
  );
}
