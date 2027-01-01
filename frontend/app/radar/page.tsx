"use client";
import { ExternalLink, Pencil, Play, Plus } from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { Dialog, Empty, Field, Form, Load, Note, Page, Panel, Tag, Thumb, useAction } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { ago, eur, num, SRC } from "@/lib/format";
import type { Watch } from "@/lib/types";

type Row = { id: number; title: string; url: string; image: string | null; price: number; shipping: number | null; condition: string; marketplace: string; first_seen: string; opportunity_id: number | null; net: number | null; product: string | null; product_key: string | null };

export default function RadarPage() {
  const w = useData<Watch[]>("/watches", 30000);
  const [q, setQ] = useState(""), [src, setSrc] = useState(""), [all, setAll] = useState(false), [edit, setEdit] = useState<Watch | "new" | null>(null), dq = useDeferredValue(q);
  const r = useData<Row[]>(`/radar?q=${encodeURIComponent(dq)}&source=${src}&everything=${all}`, 30000), act = useAction();
  const run = (x: Watch) => act.run(async () => { const o = await api<{ error: string | null }>(`/watches/${x.id}/run`, "POST"); await Promise.all([w.reload(), r.reload()]); if (o.error) throw new Error(o.error); });
  return (
    <Page title="Annonces trouvées" intro="Les annonces de produits phares repérées automatiquement." action={<button className="btn" onClick={() => setEdit("new")}><Plus size={16} />Nouvelle recherche</button>}>
      {act.error && <Note tone="bad">{act.error}</Note>}
      <Panel title="À regarder" aside={<div className="flex gap-2"><input className="field w-36" type="search" placeholder="Rechercher" aria-label="Rechercher une annonce" value={q} onChange={(e) => setQ(e.target.value)} /><select className="field w-36" aria-label="Source" value={src} onChange={(e) => setSrc(e.target.value)}><option value="">Toutes</option>{Object.entries(SRC).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>}>
        <Load error={r.error} ready={!!r.data}>{r.data?.length ? <ul className="divide-y divide-line">{r.data.map((l) => (
          <li key={l.id} className="flex items-center gap-4 py-3"><Thumb src={l.image} className="size-14" /><div className="min-w-0 flex-1"><a href={l.url} target="_blank" rel="noreferrer" className="line-clamp-2 font-medium hover:text-amber">{l.title} <ExternalLink size={13} className="inline text-mute" /></a><p className="text-sm text-mute">{l.product && `${l.product}, `}{l.marketplace}, vu {ago(l.first_seen)}</p></div>
            <div className="shrink-0 text-right text-sm"><p className="font-semibold">{eur(l.price)}</p>{l.opportunity_id ? <Link className="underline" href={`/analyse/?id=${l.opportunity_id}`}>{l.net == null ? "Analyse" : `${eur(l.net)} nets`}</Link> : l.product_key ? <Link className="underline" href={`/analyse/?p=${l.product_key}`}>Calculer</Link> : <span className="text-mute">Hors sélection</span>}</div></li>))}</ul>
          : all ? <p className="text-sm text-mute">Aucune annonce pour le moment.</p> : <div className="space-y-3 text-sm"><p>Aucun produit phare en promotion pour l'instant.</p><p className="text-mute">L'application ne peut pas lire Leboncoin toute seule, et eBay demande un accès que vous n'avez pas encore. Le plus efficace aujourd'hui : choisissez un produit, puis ouvrez la recherche déjà remplie.</p><Link href="/analyse/" className="btn btn-main">Choisir un produit</Link></div>}</Load>
        <label className="mt-4 flex items-center gap-2 border-t border-line pt-4 text-sm text-mute"><input type="checkbox" className="size-4 accent-amber" checked={all} onChange={(e) => setAll(e.target.checked)} />Afficher aussi les annonces hors sélection</label></Panel>
      <Panel title="Recherches automatiques"><Load error={w.error} ready={!!w.data}>{w.data?.length ? <ul className="divide-y divide-line">{w.data.map((x) => (
        <li key={x.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3"><div className="min-w-0 flex-1 basis-60"><p className="font-medium">{x.label} {!x.enabled && <Tag>En pause</Tag>}</p>
          <p className="text-sm text-mute">{SRC[x.connector]}{x.params.shop && ` ${x.params.shop}`}{x.query && `, « ${x.query} »`}, toutes les {Math.round(Math.max(x.interval_s, x.min_interval_s) / 60)} min</p>
          {x.last_status === "erreur" ? <p className="text-sm text-loss">{x.last_error}</p> : <p className="text-sm text-mute">{x.last_run ? `Dernière recherche ${ago(x.last_run)} : ${x.found ?? 0} annonces, ${x.fresh ?? 0} nouvelles` : "Pas encore exécutée"}</p>}</div>
          <button className="btn" disabled={act.busy} onClick={() => run(x)}><Play size={15} />Lancer</button><button className="btn" aria-label={`Modifier ${x.label}`} onClick={() => setEdit(x)}><Pencil size={15} /></button></li>))}</ul>
        : <Empty title="Aucune recherche">Commencez par le flux Dealabs ou une boutique Shopify : ces sources fonctionnent sans clé.</Empty>}</Load></Panel>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={edit === "new" ? "Nouvelle recherche" : "Modifier la recherche"}>{edit && <WatchForm w={edit === "new" ? null : edit} done={() => { setEdit(null); w.reload(); }} />}</Dialog>
    </Page>
  );
}

function WatchForm({ w, done }: { w: Watch | null; done: () => void }) {
  const [c, setC] = useState(w?.connector ?? "rss");
  const p = w?.params ?? {};
  return (
    <Form label="Enregistrer" extra={w && <button type="button" className="btn btn-bad" onClick={() => confirm("Supprimer cette recherche ? Les annonces déjà vues sont conservées.") && api(`/watches/${w.id}`, "DELETE").then(done)}>Supprimer</button>} onSubmit={async (f) => {
      const max = num(f.get("max_price")); if (max === undefined) throw new ApiError("Prix maximum invalide", 0);
      const params = Object.fromEntries(["shop", "url", "senders", "condition"].filter((k) => f.get(k)).map((k) => [k, String(f.get(k))]));
      await api(w ? `/watches/${w.id}` : "/watches", w ? "PUT" : "POST", { label: f.get("label"), connector: c, query: String(f.get("query") ?? ""), params, max_price: max, interval_s: Number(f.get("minutes")) * 60, enabled: f.get("enabled") === "on" }); done();
    }}>
      <Field label="Nom"><input className="field" name="label" defaultValue={w?.label} required minLength={2} /></Field>
      <Field label="Source"><select className="field" value={c} onChange={(e) => setC(e.target.value)}><option value="rss">Flux de bons plans (sans clé)</option><option value="shopify">Boutique Shopify (sans clé)</option><option value="ebay">eBay (clés nécessaires)</option><option value="email">Alertes e-mail Leboncoin (accès IMAP nécessaire)</option></select></Field>
      {c === "shopify" && <Field label="Domaine de la boutique" hint="Exemple : cabaia.fr. Toutes les boutiques n'ouvrent pas leur catalogue."><input className="field" name="shop" defaultValue={p.shop} required /></Field>}
      {c === "rss" && <Field label="Adresse du flux" hint="Vide : nouveautés Dealabs"><input className="field" name="url" type="url" defaultValue={p.url} /></Field>}
      {c === "email" && <Field label="Expéditeurs acceptés" hint="Vide : leboncoin.fr, ebay.fr, ebay.com"><input className="field" name="senders" defaultValue={p.senders} /></Field>}
      <Field label="Mots-clés" hint={c === "ebay" ? "Obligatoires sur eBay" : "Facultatifs : tous doivent être présents"}><input className="field" name="query" defaultValue={w?.query} required={c === "ebay"} /></Field>
      <div className="grid grid-cols-2 gap-4"><Field label="Prix maximum (€)"><input className="field" name="max_price" inputMode="decimal" defaultValue={w?.max_price ?? ""} /></Field><Field label="Fréquence (minutes)"><input className="field" name="minutes" type="number" min={1} defaultValue={w ? Math.round(w.interval_s / 60) : 30} required /></Field></div>
      {(c === "ebay" || c === "shopify") && <Field label="État des produits"><select className="field" name="condition" defaultValue={p.condition ?? ""}><option value="">{c === "shopify" ? "Neuf (par défaut)" : "Tous"}</option><option value="neuf">Neuf</option><option value="occasion">Occasion</option></select></Field>}
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="enabled" defaultChecked={w?.enabled ?? true} className="size-4 accent-amber" />Active</label>
    </Form>
  );
}
