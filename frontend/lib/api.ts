"use client";
import { useCallback, useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string) { super(message); }
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch("/api" + path, {
      method, credentials: "same-origin",
      headers: { "X-NLK": "1", "X-NLK-UI": "2", ...(body && !form ? { "Content-Type": "application/json" } : {}) },
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Serveur injoignable. Vérifiez votre connexion.", 0);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("nlk-logout"));
    throw new ApiError(typeof data?.detail === "string" ? data.detail : `Erreur ${res.status}`, res.status, data?.code);
  }
  return data as T;
}

/** Dernières réponses, pour afficher une page revisitée sans attendre. Jamais pour les pages dont les champs partent des données. */
const cache = new Map<string, unknown>();
const cacheable = (p: string) => !/^\/(settings|platforms|auth|items\/)/.test(p);
if (typeof window !== "undefined") window.addEventListener("nlk-logout", () => cache.clear());

/** Lecture d'une route, avec actualisation facultative. Une réponse tardive n'écrase jamais une plus récente. */
export function useData<T>(path: string | null, everyMs = 0) {
  const [data, setData] = useState<T | null>(() => (path ? (cache.get(path) as T) : null) ?? null);
  const [error, setError] = useState<string | null>(null);
  const seq = useRef(0);
  const reload = useCallback(async () => {
    if (!path) return;
    const n = ++seq.current;
    try {
      const d = await api<T>(path);
      if (n === seq.current) { setData(d); setError(null); if (cacheable(path)) cache.set(path, d); }
    } catch (e) {
      if (n === seq.current) setError((e as Error).message);
    }
  }, [path]);
  useEffect(() => {
    reload();
    if (!everyMs) return;
    const t = setInterval(() => { if (!document.hidden) reload(); }, everyMs);
    return () => clearInterval(t);
  }, [reload, everyMs]);
  return { data, error, reload };
}
