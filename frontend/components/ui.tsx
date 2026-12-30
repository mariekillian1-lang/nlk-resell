"use client";
import { X } from "lucide-react";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { CONF, eur, num } from "@/lib/format";

export function Page({ title, intro, action, children }: { title: string; intro?: ReactNode; action?: ReactNode; children: ReactNode }) {
  return (
    <div className="rise mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <h1 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">{title}</h1>
          {intro && <p className="mt-1 text-sm text-mute">{intro}</p>}
        </div>
        {action && <div className="flex flex-wrap gap-2">{action}</div>}
      </header>
      {children}
    </div>
  );
}

export function Panel({ title, aside, children, className = "" }: { title?: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`panel min-w-0 p-4 sm:p-5 ${className}`}>
      {title && <div className="mb-4 flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold">{title}</h2>{aside}</div>}
      {children}
    </section>
  );
}

export function Load({ error, ready, children }: { error: string | null; ready: boolean; children: ReactNode }) {
  if (error && !ready) return <Note tone="bad">{error}</Note>;
  if (!ready) return <div className="panel h-40 animate-pulse" role="status" aria-label="Chargement" />;
  return <>{error && <Note tone="bad">Données non actualisées : {error}</Note>}{children}</>;
}

export function Note({ tone = "info", children }: { tone?: "info" | "bad" | "good" | "warn"; children: ReactNode }) {
  const c = { info: "border-line", bad: "border-loss/50 text-loss", good: "border-gain/50 text-gain", warn: "border-amber/50" }[tone];
  return <div role={tone === "bad" ? "alert" : undefined} className={`rounded-lg border bg-panel px-4 py-3 text-sm ${c}`}>{children}</div>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="panel px-5 py-10 text-center"><p className="font-medium">{title}</p><div className="mx-auto mt-1 max-w-md text-sm text-mute">{children}</div></div>;
}

export function Tag({ tone = "mute", children }: { tone?: "mute" | "gain" | "loss" | "amber"; children: ReactNode }) {
  const c = { mute: "text-mute border-line", gain: "text-gain border-gain/40", loss: "text-loss border-loss/40", amber: "text-amber border-amber/40" }[tone];
  return <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${c}`}>{children}</span>;
}

export function Confidence({ level }: { level: string }) {
  return <Tag tone={level === "tres_fiable" || level === "fiable" ? "gain" : level === "a_verifier" ? "amber" : "loss"}>{CONF[level] ?? level}</Tag>;
}

export function Score({ value, big }: { value: number; big?: boolean }) {
  return (
    <span className={`inline-flex items-baseline font-semibold ${big ? "text-4xl" : "text-lg"} ${value >= 70 ? "text-gain" : value >= 50 ? "text-amber" : "text-mute"}`}>
      {value}<span className="ml-0.5 text-xs font-normal text-mute">/100</span>
    </span>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="block text-sm"><span className="mb-1 block font-medium">{label}</span>{children}{hint && <span className="mt-1 block text-xs text-mute">{hint}</span>}</label>;
}

export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (open && !d?.open) d?.showModal();
    if (!open && d?.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
      className="panel m-auto max-h-[92dvh] w-[min(42rem,94vw)] overflow-y-auto p-0 text-text">
      {open && (
        <div className="p-5">
          <div className="mb-4 flex items-start justify-between gap-4">
            <h2 className="text-lg font-semibold text-balance">{title}</h2>
            <button type="button" onClick={onClose} aria-label="Fermer" className="-m-2 cursor-pointer p-2 text-mute hover:text-text"><X size={20} /></button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  );
}

/** Exécute une action en désactivant le bouton et en affichant l'erreur réelle. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => {
    if (busy) return false;
    setBusy(true); setError(null);
    try { await fn(); return true; } catch (e) { setError((e as Error).message); return false; } finally { setBusy(false); }
  };
  return { busy, error, run, setError };
}

export function Form({ onSubmit, label, children, extra }: { onSubmit: (f: FormData) => Promise<unknown>; label: string; children: ReactNode; extra?: ReactNode }) {
  const { busy, error, run } = useAction();
  return (
    <form className="space-y-4" onSubmit={(e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const f = new FormData(e.currentTarget); run(() => onSubmit(f)); }}>
      {children}
      {error && <Note tone="bad">{error}</Note>}
      <div className="flex flex-wrap gap-2"><button className="btn btn-main" disabled={busy}>{busy ? "Un instant…" : label}</button>{extra}</div>
    </form>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "gain" | "loss" }) {
  return (
    <div className="min-w-0">
      <dt className="text-sm text-mute">{label}</dt>
      <dd className={`mt-0.5 text-xl font-semibold ${tone === "gain" ? "text-gain" : tone === "loss" ? "text-loss" : ""}`}>{value}</dd>
      {sub && <dd className="text-xs text-mute">{sub}</dd>}
    </div>
  );
}

export function Thumb({ src, className = "size-16" }: { src: string | null; className?: string }) {
  const [bad, setBad] = useState(false);
  return src && !bad
    ? <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBad(true)} className={`${className} shrink-0 rounded-lg bg-white object-contain`} />
    : <div className={`${className} grid shrink-0 place-items-center rounded-lg bg-raise p-1 text-center text-[11px] leading-tight text-mute`}>Sans photo</div>;
}

/** Plusieurs prix saisis l'un après l'autre : Entrée, « Ajouter », ou simplement quitter le champ. */
export function PriceList({ value, onChange, label, hint }: { value: number[]; onChange: (v: number[]) => void; label: string; hint?: string }) {
  const [txt, setTxt] = useState(""), [bad, setBad] = useState(false);
  const add = () => { const n = num(txt); if (n == null || n <= 0) { setBad(!!txt.trim()); return; } onChange([...value, n]); setTxt(""); setBad(false); };
  return (
    <div>
      <Field label={label} hint={hint}><span className="flex gap-2">
        <input className="field" inputMode="decimal" enterKeyHint="done" placeholder="Exemple : 38" value={txt} aria-invalid={bad} onChange={(e) => { setTxt(e.target.value); setBad(false); }} onBlur={add} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
        <button type="button" className="btn" onClick={add}>Ajouter</button></span></Field>
      {bad && <p role="alert" className="mt-1 text-xs text-loss">Un seul prix à la fois, par exemple 38 ou 38,50</p>}
      {!!value.length && <ul className="mt-2 flex flex-wrap gap-2">{value.map((p, i) => <li key={i}><button type="button" aria-label={`Retirer ${eur(p)}`} className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-lg border border-line bg-raise px-3 text-sm hover:border-loss" onClick={() => onChange(value.filter((_, j) => j !== i))}>{eur(p)}<X size={13} className="text-mute" /></button></li>)}</ul>}
    </div>
  );
}
