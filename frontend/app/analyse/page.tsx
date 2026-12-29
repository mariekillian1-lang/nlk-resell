"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Cascade } from "@/components/charts";
import { Decide, Risks } from "@/components/opps";
import { Confidence, Field, Form, Load, Note, Page, Panel, Score, Stat, Tag, Thumb } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { ago, day, eur, num, OPP, pct } from "@/lib/format";
import type { Category, Est, OppFull } from "@/lib/types";

export default function AnalysePage() { return <Suspense><Switch /></Suspense>; }
function Switch() { const id = useSearchParams().get("id"); return id && /^\d+$/.test(id) ? <Detail id={id} /> : <Tools />; }

function Detail({ id }: { id: string }) {
  const { data: o, error, reload } = useData<OppFull>(`/opportunities/${id}`);
  const v = o?.analysis.valuation;
  return (
    <Page title="Analyse du produit"><Load error={error} ready={!!o}>{o && v && <>
      <section className="panel p-5"><div className="flex flex-col gap-5 sm:flex-row"><Thumb src={o.image} className="size-44" />
        <div className="min-w-0 flex-1"><div className="flex items-start justify-between gap-4"><h2 className="text-xl font-semibold text-pretty">{o.title}</h2><Score value={o.score} big /></div>
          <div className="mt-2 flex flex-wrap gap-1.5"><Confidence level={o.confidence} /><Tag>{OPP[o.status]}</Tag></div>
          <p className="mt-3 text-sm">{o.analysis.explanation}</p>
          {!!o.analysis.reasons.length && <div className="mt-3"><Note tone="warn">Non retenue : {o.analysis.reasons.join(" ; ")}.</Note></div>}
          <div className="mt-4"><Decide key={`${o.cost}`} o={o} onDone={reload} /></div></div></div></section>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Où va l'argent de la vente">{o.analysis.est ? <><Cascade est={o.analysis.est} detail /><dl className="mt-5 grid grid-cols-2 gap-4 border-t border-line pt-4 sm:grid-cols-4"><Stat label="ROI" value={pct(o.roi_pct)} /><Stat label="Marge nette" value={pct(o.margin_pct)} /><Stat label="Immobilisé" value={eur(o.cost)} /><Stat label="Net si revente basse" value={eur(o.net_low)} tone={(o.net_low ?? 0) < 0 ? "loss" : undefined} /></dl></> : <p className="text-sm text-mute">Calcul impossible sans prix de vente relevés pour cette cote.</p>}</Panel>
        <Panel title="Détail du score"><ul className="space-y-2.5 text-sm">{o.analysis.parts.map((p) => <li key={p.critere}><div className="flex justify-between gap-3"><span>{p.critere} <span className="text-mute">{p.critere === "Fiabilité des données" ? "" : p.detail}</span></span><span className="shrink-0 text-mute">{p.points.toLocaleString("fr-FR")}/{p.max}</span></div><div className="mt-1 h-1.5 rounded bg-raise"><div className="h-1.5 rounded bg-amber" style={{ width: `${(p.points / p.max) * 100}%` }} /></div></li>)}</ul></Panel>
        <Panel title="Produit et vendeur"><dl className="grid grid-cols-2 gap-4 text-sm">{([
          ["Marque", o.brand ?? o.ref_brand ?? "Inconnue"], ["Référence", o.ref_model ?? "Inconnue"], ["Catégorie", o.category_label ?? "Inconnue"], ["État", o.condition === "inconnu" ? "Inconnu" : o.condition], ["Prix affiché", eur(o.price)], ["Livraison", eur(o.shipping)],
          ["Vendeur", o.seller ?? "Inconnu"], ["Avis positifs", o.seller_score == null ? "Inconnu" : `${pct(o.seller_score)} (${o.seller_reviews ?? "?"} avis)`], ["Offres comparables vues", o.competitors ?? "Inconnu"], ["Temps de vente estimé", v.days_to_sell == null ? "Inconnu" : `${v.days_to_sell} jours`], ["Plateforme", o.marketplace], ["Vérifié", ago(o.verified_at)],
        ] as [string, string | number][]).map(([k, x]) => <div key={k} className="min-w-0"><dt className="text-mute">{k}</dt><dd className="font-medium break-words">{x}</dd></div>)}</dl><Risks o={o} /></Panel>
        <Panel title="Hypothèses de calcul"><ul className="list-disc space-y-2 pl-5 text-sm text-mute">{o.analysis.hypotheses.map((h) => <li key={h}>{h}</li>)}</ul></Panel>
        <Panel title={`Ventes relevées${o.ref_label ? ` : ${o.ref_label}` : ""}`}>{o.ref_prices.length ? <table className="w-full text-sm"><tbody>{o.ref_prices.map((p, i) => <tr key={i} className="border-b border-line last:border-0"><td className="py-2">{day(p.observed_on)}</td><td className="text-mute">{p.source}{p.kind === "affiche" && " (prix affiché, non compté)"}</td><td className="text-right font-medium">{eur(p.price)}</td></tr>)}</tbody></table> : <p className="text-sm text-mute">Aucun prix relevé.</p>}</Panel>
        <Panel title="Historique du prix de l'annonce"><ul className="text-sm">{o.history.map((h) => <li key={h.at} className="flex justify-between border-b border-line py-2 last:border-0"><span className="text-mute">{day(h.at)}</span><span className="font-medium">{eur(h.price)}</span></li>)}</ul></Panel>
      </div></>}</Load></Page>
  );
}

const money = (f: FormData, k: string, need = false) => { const n = num(f.get(k)); if (n === undefined || (need && n == null)) throw new ApiError("Vérifiez les montants saisis (exemple : 12,50)", 0); return n; };

function Tools() {
  const router = useRouter(), cats = useData<{ categories: Category[] }>("/settings");
  const [none, setNone] = useState(false), [est, setEst] = useState<Est | null>(null);
  return (
    <Page title="Analyse" intro="Pour une annonce trouvée vous-même sur Leboncoin, Vinted, en brocante ou ailleurs.">
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Analyser une annonce"><Form label="Analyser" onSubmit={async (f) => { setNone(false); const r = await api<{ opportunity_id: number | null }>("/listings", "POST", { title: f.get("title"), url: f.get("url"), marketplace: f.get("marketplace"), condition: f.get("condition"), price: money(f, "price", true), shipping: money(f, "shipping") }); if (r.opportunity_id) router.push(`/analyse/?id=${r.opportunity_id}`); else setNone(true); }}>
          <Field label="Titre exact de l'annonce"><input className="field" name="title" required minLength={3} /></Field><Field label="Lien"><input className="field" name="url" type="url" required /></Field>
          <div className="grid grid-cols-2 gap-4"><Field label="Prix (€)"><input className="field" name="price" inputMode="decimal" required /></Field><Field label="Livraison (€)" hint="Vide si inconnue"><input className="field" name="shipping" inputMode="decimal" /></Field><Field label="Plateforme"><input className="field" name="marketplace" defaultValue="Leboncoin" required minLength={2} /></Field><Field label="État"><select className="field" name="condition"><option value="occasion">Occasion</option><option value="neuf">Neuf</option><option value="inconnu">Inconnu</option></select></Field></div>
          {none && <Note tone="warn">Aucune de vos cotes ne correspond à ce titre, donc aucune estimation fiable. <Link className="underline" href="/cotes/">Créer une cote</Link></Note>}</Form></Panel>
        <Panel title="Calculateur de rentabilité"><Form label="Calculer" onSubmit={async (f) => setEst(await api<Est>("/calculate", "POST", { price: money(f, "price", true), shipping: money(f, "shipping"), resale: money(f, "resale", true), other: money(f, "other") ?? 0, category: f.get("category") }))}>
          <div className="grid grid-cols-2 gap-4"><Field label="Prix d'achat (€)"><input className="field" name="price" inputMode="decimal" required /></Field><Field label="Livraison (€)" hint="Vide : valeur des paramètres"><input className="field" name="shipping" inputMode="decimal" /></Field><Field label="Prix de revente (€)"><input className="field" name="resale" inputMode="decimal" required /></Field><Field label="Autres frais (€)"><input className="field" name="other" inputMode="decimal" /></Field></div>
          <Field label="Catégorie" hint="Détermine la commission eBay"><select className="field" name="category">{cats.data?.categories.map((c) => <option key={c.slug} value={c.slug}>{c.label} ({c.ebay_fee_pct} %)</option>)}</select></Field></Form>
          {est && <div className="mt-5 border-t border-line pt-5"><Cascade est={est} detail /><p className="mt-3 text-sm text-mute">ROI {pct(est.roi_pct)}, marge nette {pct(est.margin_pct)}.</p></div>}</Panel>
      </div>
    </Page>
  );
}
