"use client";
import { Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { Cascade } from "@/components/charts";
import { Decide, Risks } from "@/components/opps";
import { ProductRow, proof, ready, Search, SoldLink } from "@/components/products";
import { Confidence, Dialog, Empty, Field, Form, Load, Note, Page, Panel, PriceList, Score, Stat, Tag, Thumb } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { ago, day, eur, num, OPP, pct } from "@/lib/format";
import type { Category, OppFull, Product, Verdict } from "@/lib/types";

export default function AnalysePage() { return <Suspense><Switch /></Suspense>; }
function Switch() {
  const s = useSearchParams(), id = s.get("id"), p = s.get("p");
  return id && /^\d+$/.test(id) ? <Detail id={id} /> : p && /^[\w-]+$/.test(p) ? <ProductPage key={p} k={p} /> : <Products />;
}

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

function Products() {
  const { data, error } = useData<Product[]>("/products"), cats = useData<{ categories: Category[] }>("/settings").data?.categories;
  const router = useRouter(), [q, setQ] = useState(""), [add, setAdd] = useState(false);
  const flat = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const shown = data?.filter((p) => flat(p.label + p.group).includes(flat(q.trim()))) ?? [];
  const groups = [...new Set(shown.map((p) => p.group))];
  return (
    <Page title="Produits phares" intro="Choisissez un produit : l'application vous dit combien le payer au maximum pour gagner de l'argent." action={<button className="btn" onClick={() => setAdd(true)}><Plus size={16} />Autre objet</button>}>
      <input className="field" type="search" placeholder="Chercher un produit, exemple : Mario" aria-label="Chercher un produit" value={q} onChange={(e) => setQ(e.target.value)} />
      <Load error={error} ready={!!data}>
        {!shown.length && <Empty title="Produit absent de la liste">Ajoutez-le avec le bouton « Autre objet ».</Empty>}
        <div className="grid items-start gap-6 lg:grid-cols-2">{groups.map((g) => <Panel key={g} title={g}><ul className="-my-2 divide-y divide-line">{shown.filter((p) => p.group === g).map((p) => <ProductRow key={p.key} p={p} />)}</ul></Panel>)}</div>
        <p className="text-sm text-mute">Liste établie à partir des ventes mondiales publiées par Nintendo, Sony et Take-Two, téléchargements compris pour les jeux. Un produit très vendu se revend plus facilement, mais le bénéfice dépend toujours du prix d'achat.</p>
      </Load>
      <Dialog open={add} onClose={() => setAdd(false)} title="Ajouter un autre objet">{add && <Form label="Continuer" onSubmit={async (f) => { const r = await api<{ id: number }>("/refs", "POST", { label: String(f.get("label")).trim(), category: f.get("category") }); router.push(`/analyse/?p=ref-${r.id}`); }}>
        <Field label="Nom précis" hint="Marque et modèle"><input className="field" name="label" required minLength={3} maxLength={200} placeholder="Exemple : Sony WH-CH520" /></Field>
        <Field label="Type d'objet"><select className="field" name="category" defaultValue="divers">{cats?.map((c) => <option key={c.slug} value={c.slug}>{c.label}</option>)}</select></Field></Form>}</Dialog>
    </Page>
  );
}

function ProductPage({ k }: { k: string }) {
  const { data, error, reload } = useData<Product[]>("/products"), queue = useRef(Promise.resolve()), [err, setErr] = useState("");
  const from = useSearchParams(), shop = from.get("chez"), price = Number(from.get("prix")) || 0;
  const p = data?.find((x) => x.key === k);
  // À la file : des prix saisis très vite sont tous enregistrés, dans l'ordre.
  const sync = (job: () => Promise<unknown>) => { queue.current = queue.current.then(async () => { try { setErr(""); await job(); } catch (e) { setErr((e as Error).message); } await reload(); }); };
  const open = p?.sold.filter((x) => !x.own) ?? [];
  return (
    <Page title={p?.label ?? "Produit"} intro={p?.proof ? <>{proof(p)} dans le monde. <a className="underline" href={p.proof.url} target="_blank" rel="noreferrer">Source : {p.proof.by}</a>, {p.proof.at}. {p.proof.note}</> : undefined} action={<Link href="/analyse/" className="btn">Tous les produits</Link>}>
      <Load error={error} ready={!!data}>{!p ? <Empty title="Produit introuvable">Revenez à la liste des produits.</Empty> : <>
        {shop && price && <Note>Annonce choisie : {eur(price + (Number(from.get("port")) || 0))} chez {shop}. {p.sold.length < 2 ? "Entrez deux prix de vente ci-dessous : le verdict s'affichera en bas de page." : "Le verdict est en bas de page."}</Note>}
        {p.counterfeit_risk && <Note tone="warn">Ce type d'objet est souvent copié. Demandez une preuve d'achat.</Note>}
        <div className="grid items-start gap-6 lg:grid-cols-2">
          <Panel title="1. À combien se vend-il ?"><div className="space-y-4">
            <p className="text-sm text-mute">Ouvrez eBay : les ventes déjà conclues s'affichent. Recopiez ici 3 à 5 prix d'objets en bon état, sans les frais de port.</p>
            <SoldLink p={p} />
            <PriceList value={open.map((x) => x.price)} label="Prix vendu (€)" onChange={(v) => sync(async () => {
              if (v.length > open.length) await api(`/products/${k}/prices`, "POST", { price: v[v.length - 1] });
              else { const at = open.findIndex((x, i) => x.price !== v[i]); await api(`/ref-prices/${open[at].id}`, "DELETE"); }
            })} />
            {err && <Note tone="bad">{err}</Note>}
          </div></Panel>
          <Panel title="2. Combien le payer ?"><div aria-live="polite" className="space-y-4">
            {ready(p) ? <><div><p className="text-5xl font-semibold tracking-tight text-gain">{eur(p.max_total)}</p><p className="mt-1">au maximum, livraison comprise</p></div>
              <p className="text-sm text-mute">Revendu autour de {eur(p.resale)}, il vous resterait au moins {eur(p.goal)} après tous les frais{p.sold.length < 4 && `. Estimation sur ${p.sold.length} ventes : ajoutez-en jusqu'à 4 pour plus de sûreté`}.</p>
              <Search p={p} /></>
              : p.mixed ? <Note tone="warn">Ces prix sont trop différents pour être le même objet. Retirez ceux qui ne correspondent pas.</Note>
              : p.max_total != null ? <Note tone="bad">Pas rentable : vendu {eur(p.resale)}, les frais ne laissent pas {eur(p.goal)} de bénéfice. Choisissez un autre produit.</Note>
              : <p className="py-4 text-mute">{p.sold.length ? "Encore un prix et vous aurez la réponse." : "La réponse s'affiche dès que deux prix sont saisis."}</p>}
          </div></Panel>
        </div>
        {p.sold.length >= 2 && !p.mixed && p.max_total != null && <Found p={p} />}
      </>}</Load>
    </Page>
  );
}

/** Une annonce précise a été repérée : verdict détaillé, puis enregistrement pour décision. */
function Found({ p }: { p: Product }) {
  const from = useSearchParams(), shop = from.get("chez") ?? "", fr = (k: string) => (from.get(k) ?? "").replace(".", ",");
  const router = useRouter(), [price, setPrice] = useState(fr("prix")), [ship, setShip] = useState(fr("port")), [r, setR] = useState<Verdict | null>(null), [err, setErr] = useState("");
  const n = num(price), s = num(ship), body = n && s !== undefined ? JSON.stringify({ price: n, shipping: s, category: p.category, prices: p.sold.map((x) => x.price) }) : null;
  useEffect(() => {
    if (!body) { setR(null); setErr(""); return; }
    let live = true;
    const t = setTimeout(() => api<Verdict>("/check", "POST", JSON.parse(body)).then((x) => { if (live) { setR(x); setErr(""); } }, (e: Error) => { if (live) { setR(null); setErr(e.message); } }), 250);
    return () => { live = false; clearTimeout(t); };
  }, [body]);
  const v = r && r.verdict !== "inconnu" ? VERDICT[r.verdict] : null;
  return (
    <Panel title="3. Vous avez trouvé une annonce ?"><div className="grid items-start gap-6 lg:grid-cols-2">
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-4"><Field label="Prix demandé (€)"><input className="field" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="Exemple : 20" /></Field><Field label="Livraison (€)" hint="0 si remise en main propre"><input className="field" inputMode="decimal" value={ship} onChange={(e) => setShip(e.target.value)} placeholder="Inconnue" /></Field></div>
        {(n === undefined || s === undefined) && <Note tone="bad">Montant invalide. Exemple : 12,50</Note>}{err && <Note tone="bad">{err}</Note>}
        {v && r && <div><p className={`text-3xl font-semibold tracking-tight ${v[1]}`}>{v[0]}</p><p className="mt-1 text-sm">{r.over_budget ? "Au-dessus de votre budget disponible." : v[2]}</p></div>}
        {r && (r.verdict === "oui" || r.verdict === "prudence") && !r.over_budget && <Form label="Garder cette annonce" onSubmit={async (f) => {
          const o = await api<{ opportunity_id: number | null }>("/listings", "POST", { title: p.label, url: String(f.get("url")).trim(), marketplace: f.get("marketplace"), condition: f.get("condition"), price: n, shipping: s });
          router.push(o.opportunity_id ? `/analyse/?id=${o.opportunity_id}` : "/radar/"); }}>
          <Field label="Lien de l'annonce"><input className="field" name="url" type="url" required placeholder="https://" defaultValue={/^https:\/\//.test(from.get("lien") ?? "") ? from.get("lien")! : ""} /></Field>
          <div className="grid grid-cols-2 gap-4"><Field label="Vu sur"><select className="field" name="marketplace">{shop.length >= 2 && <option>{shop}</option>}<option>Leboncoin</option><option>eBay</option><option>Brocante</option><option>Autre</option></select></Field><Field label="État"><select className="field" name="condition"><option value="occasion">Occasion</option><option value="neuf">Neuf</option></select></Field></div>
          <p className="text-sm text-mute">Rien n'est acheté : vous décidez ensuite.</p></Form>}
      </div>
      {r?.est ? <div><p className="mb-3 text-sm font-medium">Si vous le revendez {eur(r.est.resale)}</p><Cascade est={r.est} detail /></div> : <p className="text-sm text-mute">Entrez son prix : le détail de ce que vous gagnez s'affiche ici, frais par frais.</p>}
    </div></Panel>
  );
}
