"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Cascade } from "@/components/charts";
import { Decide, Risks } from "@/components/opps";
import { Confidence, Dialog, Field, Form, Load, Note, Page, Panel, PriceList, Score, Stat, Tag, Thumb } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { ago, day, eur, num, OPP, pct } from "@/lib/format";
import type { Category, OppFull, Verdict } from "@/lib/types";

export default function AnalysePage() { return <Suspense><Switch /></Suspense>; }
function Switch() { const id = useSearchParams().get("id"); return id && /^\d+$/.test(id) ? <Detail id={id} /> : <Tools />; }

function Detail({ id }: { id: string }) {
  const { data: o, error, reload } = useData<OppFull>(`/opportunities/${id}`);
  const v = o?.analysis.valuation;
  return (
    <Page title="Analyse"><Load error={error} ready={!!o}>{o && v && <>
      <section className="panel p-5"><div className="flex flex-col gap-5 sm:flex-row"><Thumb src={o.image} className="size-44" />
        <div className="min-w-0 flex-1"><div className="flex items-start justify-between gap-4"><h2 className="text-xl font-semibold text-pretty">{o.title}</h2><Score value={o.score} big /></div>
          <div className="mt-2 flex flex-wrap gap-1.5"><Confidence level={o.confidence} /><Tag>{OPP[o.status]}</Tag></div>
          <p className="mt-3 text-sm">{o.analysis.explanation}</p>
          {!!o.analysis.reasons.length && <div className="mt-3"><Note tone="warn">Non retenue : {o.analysis.reasons.join(" ; ")}.</Note></div>}
          <div className="mt-4"><Decide key={`${o.cost}`} o={o} onDone={reload} /></div></div></div></section>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Où va l'argent de la vente">{o.analysis.est ? <><Cascade est={o.analysis.est} detail /><dl className="mt-5 grid grid-cols-2 gap-4 border-t border-line pt-4 sm:grid-cols-4"><Stat label="ROI" value={pct(o.roi_pct)} /><Stat label="Marge nette" value={pct(o.margin_pct)} /><Stat label="Immobilisé" value={eur(o.cost)} /><Stat label="Net si revente basse" value={eur(o.net_low)} tone={(o.net_low ?? 0) < 0 ? "loss" : undefined} /></dl></> : <p className="text-sm text-mute">Calcul impossible sans prix de vente relevés.</p>}</Panel>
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

const VERDICT = {
  oui: ["Bonne affaire", "text-gain", "Rentable, même au prix de vente le plus prudent."],
  prudence: ["À étudier", "text-amber", "Rentable au prix médian, mais avec un risque."],
  non: ["À éviter", "text-loss", "Il ne vous resterait pas assez après les frais."],
  incoherent: ["Prix trop différents", "text-amber", "Ces ventes ne concernent sans doute pas le même objet. Retirez celles qui ne correspondent pas."],
} as const;

/** Tout se calcule pendant la saisie. Rien n'est enregistré avant « Garder cet objet ». */
function Tools() {
  const router = useRouter(), cats = useData<{ categories: Category[] }>("/settings").data?.categories;
  const [price, setPrice] = useState(""), [ship, setShip] = useState(""), [cat, setCat] = useState(""), [prices, setPrices] = useState<number[]>([]);
  const [r, setR] = useState<Verdict | null>(null), [err, setErr] = useState(""), [keep, setKeep] = useState(false);
  const p = num(price), s = num(ship), body = p && s !== undefined ? JSON.stringify({ price: p, shipping: s, category: cat || "divers", prices }) : null;
  useEffect(() => {
    if (!body) { setR(null); setErr(""); return; }
    let live = true;
    const t = setTimeout(() => api<Verdict>("/check", "POST", JSON.parse(body)).then((x) => { if (live) { setR(x); setErr(""); } }, (e: Error) => { if (live) { setR(null); setErr(e.message); } }), 250);
    return () => { live = false; clearTimeout(t); };
  }, [body]);
  const v = r && r.verdict !== "inconnu" ? VERDICT[r.verdict] : null;
  return (
    <Page title="Vérifier un objet" intro="Un objet vous intéresse ? Entrez son prix : vous saurez tout de suite à combien il faut le revendre.">
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Panel><div className="space-y-5">
          <div className="grid grid-cols-2 gap-4"><Field label="Prix d'achat (€)"><input className="field" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="Exemple : 25" /></Field><Field label="Livraison (€)" hint="0 si remise en main propre"><input className="field" inputMode="decimal" value={ship} onChange={(e) => setShip(e.target.value)} placeholder="Inconnue" /></Field></div>
          {(p === undefined || s === undefined) && <Note tone="bad">Montant invalide. Exemple : 12,50</Note>}
          <Field label="Type d'objet"><select className="field" value={cat || "divers"} onChange={(e) => setCat(e.target.value)}>{(cats ?? [{ slug: "divers", label: "Équipements divers" }]).map((c) => <option key={c.slug} value={c.slug}>{c.label}</option>)}</select></Field>
          <PriceList value={prices} onChange={setPrices} label="À combien s'est-il déjà vendu ? (€)" hint="Uniquement des ventes conclues, par exemple avec le filtre « Objets vendus » d'eBay. Deux au minimum, quatre c'est mieux." />
        </div></Panel>
        <Panel><div aria-live="polite">
          {err && <Note tone="bad">{err}</Note>}
          {!r && !err && <p className="py-8 text-center text-sm text-mute">Le résultat s'affiche ici dès que vous entrez un prix d'achat.</p>}
          {r && <div className="space-y-5">
            {v ? <div><p className={`text-3xl font-semibold tracking-tight ${v[1]}`}>{v[0]}</p><p className="mt-1 text-sm">{r.verdict === "prudence" && r.over_budget ? "Rentable, mais au-dessus de votre budget disponible." : v[2]}</p></div>
              : <div><p className="text-sm text-mute">Achetez seulement s'il se revend au moins</p><p className="text-4xl font-semibold tracking-tight">{eur(r.goal_price)}</p><p className="mt-1 text-sm text-mute">pour gagner {eur(r.goal)} après tous les frais</p></div>}
            {r.est && r.verdict !== "incoherent" && <dl className="grid grid-cols-2 gap-4"><Stat label="Bénéfice net estimé" value={eur(r.est.net)} tone={r.est.net > 0 ? "gain" : "loss"} sub={`si vendu ${eur(r.est.resale)}`} /><Stat label="Si vente au prix bas" value={eur(r.net_low)} tone={(r.net_low ?? 0) < 0 ? "loss" : undefined} /></dl>}
            <dl className="grid grid-cols-2 gap-4 border-t border-line pt-4">{v && <Stat label="Prix de revente à viser" value={eur(r.goal_price)} sub={`pour gagner ${eur(r.goal)}`} />}<Stat label="Sans perte à partir de" value={eur(r.break_even)} /><Stat label="Coût total d'achat" value={eur(r.capital)} sub={s == null ? "livraison supposée" : undefined} tone={r.over_budget ? "loss" : undefined} />{!v && <Stat label="Budget disponible" value={eur(Math.max(0, r.available))} />}</dl>
            {r.sold >= 2 && r.sold < 4 && <p className="text-sm text-mute">Estimation fondée sur {r.sold} ventes seulement : ajoutez-en jusqu'à 4 pour plus de sûreté.</p>}
            {r.over_budget && <Note tone="warn">Cet achat dépasse votre budget disponible ({eur(Math.max(0, r.available))}).</Note>}
            {r.est && <details><summary className="cursor-pointer text-sm font-medium">Voir tous les frais</summary><div className="mt-3"><Cascade est={r.est} detail /></div></details>}
            {r.sold >= 2 && <button className="btn btn-main w-full" onClick={() => setKeep(true)}>Garder cet objet</button>}
          </div>}</div></Panel>
      </div>
      <Dialog open={keep} onClose={() => setKeep(false)} title="Garder cet objet">{keep && <Form label="Enregistrer" onSubmit={async (f) => {
        const o = await api<{ opportunity_id: number | null }>("/check/keep", "POST", { title: String(f.get("title")).trim(), url: String(f.get("url")).trim(), marketplace: f.get("marketplace"), condition: f.get("condition"), price: p, shipping: s, category: cat || "divers", prices });
        router.push(o.opportunity_id ? `/analyse/?id=${o.opportunity_id}` : "/cotes/"); }}>
        <Field label="Nom précis de l'objet" hint="Marque et modèle. Les prochaines annonces du même objet seront reconnues grâce à ce nom."><input className="field" name="title" required minLength={3} maxLength={200} placeholder="Exemple : Sony WH-CH520" /></Field>
        <Field label="Lien de l'annonce"><input className="field" name="url" type="url" required placeholder="https://" /></Field>
        <div className="grid grid-cols-2 gap-4"><Field label="Vu sur"><input className="field" name="marketplace" defaultValue="Leboncoin" required minLength={2} /></Field><Field label="État"><select className="field" name="condition"><option value="occasion">Occasion</option><option value="neuf">Neuf</option><option value="inconnu">Inconnu</option></select></Field></div>
        <p className="text-sm text-mute">Rien n'est acheté : l'objet est enregistré avec son analyse, et vous décidez ensuite.</p></Form>}</Dialog>
    </Page>
  );
}
