"use client";
import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { ago, eur, OPP } from "@/lib/format";
import type { Opp } from "@/lib/types";
import { Cascade } from "./charts";
import { useMe } from "./shell";
import { Confidence, Note, Score, Tag, Thumb } from "./ui";

export function OppCard({ o, actions, onDone }: { o: Opp; actions?: boolean; onDone?: () => void }) {
  return (
    <article className="panel p-4 sm:p-5">
      <div className="flex gap-4">
        <Thumb src={o.image} className="size-20 sm:size-24" />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            <h2 className="leading-snug font-semibold text-pretty"><Link href={`/analyse/?id=${o.id}`} className="hover:text-amber">{o.title}</Link></h2>
            <Score value={o.score} />
          </div>
          <p className="mt-1 text-sm text-mute">{o.marketplace}, {o.condition === "inconnu" ? "état inconnu" : o.condition}, vérifié {ago(o.verified_at)}</p>
          <div className="mt-2 flex flex-wrap gap-1.5"><Confidence level={o.confidence} />{o.status !== "en_attente" && <Tag>{OPP[o.status]}</Tag>}</div>
        </div>
      </div>
      <dl className="mt-4 grid grid-cols-3 gap-3 text-sm">
        <div><dt className="text-mute">Coût total</dt><dd className="font-semibold">{eur(o.cost ?? o.price)}</dd></div>
        <div><dt className="text-mute">Revente estimée</dt><dd className="font-semibold">{eur(o.resale)}</dd></div>
        <div><dt className="text-mute">Net estimé</dt><dd className={`font-semibold ${o.net == null ? "" : o.net > 0 ? "text-gain" : "text-loss"}`}>{eur(o.net)}</dd></div>
      </dl>
      {o.analysis.est && <div className="mt-3"><Cascade est={o.analysis.est} /></div>}
      {actions && (
        <>
          <p className="mt-4 text-sm">{o.analysis.explanation}</p>
          <Risks o={o} />
          <div className="mt-4"><Decide o={o} onDone={onDone} /></div>
        </>
      )}
    </article>
  );
}

export function Risks({ o }: { o: Opp }) {
  if (!o.analysis.risks.length) return null;
  return <ul className="mt-3 space-y-1 text-sm">{o.analysis.risks.map((r) => <li key={r.texte} className={r.niveau === "bloquant" ? "text-loss" : "text-mute"}>{r.niveau === "bloquant" ? "Bloquant" : "Attention"} : {r.texte}</li>)}</ul>;
}

/** ACCEPTER / REFUSER. Le serveur revérifie l'offre, le prix et le budget ; rien n'est jamais payé ici. */
export function Decide({ o, onDone }: { o: Opp; onDone?: () => void }) {
  const me = useMe();
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ text: string; tone: "bad" | "good" | "warn" } | null>(null);
  const [ask, setAsk] = useState(false);
  const [won, setWon] = useState<string | null>(null);

  async function accept(confirmed: boolean) {
    setBusy("ok"); setMsg(null);
    try {
      const r = await api<{ url: string }>(`/opportunities/${o.id}/accept`, "POST", { seen_cost: o.cost, confirmed });
      setWon(r.url);
      setMsg({ tone: "good", text: `${eur(o.cost)} réservés. Payez sur le site du vendeur, puis indiquez le prix réel dans Achats.` });
    } catch (e) {
      const code = (e as ApiError).code;
      if (code === "a_confirmer") setAsk(true);
      setMsg({ tone: code === "a_confirmer" ? "warn" : "bad", text: (e as Error).message });
      if (code && code !== "a_confirmer") onDone?.();
    }
    setBusy(null);
  }
  async function refuse() {
    setBusy("no");
    try { await api(`/opportunities/${o.id}/refuse`, "POST", {}); onDone?.(); } catch (e) { setMsg({ tone: "bad", text: (e as Error).message }); }
    setBusy(null);
  }

  if (won) return <div className="space-y-3"><Note tone="good">{msg?.text}</Note><div className="flex flex-wrap gap-2"><a className="btn btn-main" href={won} target="_blank" rel="noreferrer">Ouvrir la page du vendeur <ExternalLink size={16} /></a><Link className="btn" href="/achats/">Voir dans Achats</Link></div></div>;
  if (o.status !== "en_attente") return <a className="btn" href={o.url} target="_blank" rel="noreferrer">Voir l'annonce <ExternalLink size={16} /></a>;
  return (
    <div className="space-y-3">
      {msg && <Note tone={msg.tone}>{msg.text}</Note>}
      <div className="flex flex-wrap gap-2">
        {me.role === "admin" && <button className="btn btn-main px-6 font-semibold" disabled={!!busy} onClick={() => accept(ask)}>{busy === "ok" ? "Vérification…" : ask ? "J'AI VÉRIFIÉ, ACCEPTER" : "ACCEPTER"}</button>}
        {me.role === "admin" && <button className="btn btn-bad px-6 font-semibold" disabled={!!busy} onClick={refuse}>REFUSER</button>}
        <a className="btn" href={o.url} target="_blank" rel="noreferrer">Voir l'annonce <ExternalLink size={16} /></a>
      </div>
    </div>
  );
}
