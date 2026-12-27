'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, useContext, useState } from 'react';
import { api, type Project } from './api';

type Value = { project: Project | null; projects: Project[]; select: (id: string) => void; refresh: () => Promise<void> };
const Ctx = createContext<Value | null>(null);
const KEY = 'lumenos.project';
const stored = () => { try { return localStorage.getItem(KEY); } catch { return null; } };

export function ProjectProvider({ children, fallback }: { children: React.ReactNode; fallback: React.ReactNode }) {
  const client = useQueryClient();
  const { data, error } = useQuery({ queryKey: ['projects'], queryFn: () => api<Project[]>('/projects') });
  const [chosen, setChosen] = useState<string | null>(null);
  if (!data) return error ? <p role="alert" className="p-10 text-alert">{(error as Error).message}</p> : <>{fallback}</>;
  const id = chosen ?? stored();
  const value: Value = {
    projects: data, project: data.find((p) => p.id === id) ?? data[0] ?? null,
    select: (next) => { setChosen(next); try { localStorage.setItem(KEY, next); } catch { /* private mode */ } },
    refresh: () => client.invalidateQueries({ queryKey: ['projects'] }),
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useProjects = () => useContext(Ctx)!;
/** For pages under the shell, which only renders them once a project exists. */
export const useProject = () => useContext(Ctx)!.project!;
