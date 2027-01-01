"use client";
import { ArrowRight, ExternalLink, RotateCw } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Load, Note, Page, Panel, Tag, Thumb } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { eur } from "@/lib/format";
import type { Deal, Product } from "@/lib/types";

/** Gardé le temps autorisé par la source (moins de 10 minutes), pour revenir sur la page sans tout relancer. */
let kept: { at: number; list: Deal[] } = { at: 0, list: [] };
const KEEP = 8 * 60_000;
if (typeof window !== "undefined") window.addEventListener("nlk-logout", () => { kept = { at: 0, list: [] }; });

const gain = (d: Deal) => d.offers[0]?.net ?? -Infinity;
const total = (o: Deal["offers"][0]) => o.price + (o.shipping ?? 0);

export default function DealsPage() {
  const products = useData<Product[]>("/products"), keys = products.data?.map((p) => p.key).join(",");
  const [list, setList] = useState<Deal[]>([]), [done, setDone] = useState(0), [all, setAll] = useState(0), [err, setErr] = useState(""), [missed, setMissed] = useState(0), [turn, setTurn] = useState(0);
  const force = useRef(false);
  useEffect(() => {
    if (!keys) return;
    const ks = keys.split(","), fresh = !force.current && Date.now() - kept.at < KEEP ? kept : { at: Date.now(), list: [] as Deal[] };
    force.current = false; kept = fresh;
    let live = true;
    setAll(ks.length); setErr(""); setMissed(0); setList(fresh.list);
    const todo = ks.filter((k) => !fresh.list.some((d) => d.key === k));
    setDone(ks.length - todo.length);
    (async () => {
      let fails = 0;
      for (const k of todo) {
        if (!live) return;
        try { const d = await api<Deal>(`/deals/${k}`); fails = 0; fresh.list = [...fresh.list, d]; if (live) setList(fresh.list); }
        catch (e) {
          if (!live || (e as ApiError).status === 401) return;
          setMissed((n) => n + 1);
          if (++fails === 3) { setErr((e as Error).message); setDone(ks.length); return; } // source en panne : inutile d'insister
        }
        if (live) setDone((n) => n + 1);
      }
    })();
    return () => { live = false; };
  }, [keys, turn]);
  const sorted = [...list].sort((a, b) => gain(b) - gain(a)), good = sorted.filter((d) => gain(d) > 0), rest = sorted.filter((d) => gain(d) <= 0), busy = !!all && done < all;
  return (
    <Page title="Acheter et revendre" intro="Des occasions en stock maintenant, avec le lien pour acheter, le prix de revente et ce qu'il vous reste après tous les frais." action={<button className="btn" disabled={busy || !all} onClick={() => { force.current = true; setTurn((n) => n + 1); }}><RotateCw size={15} />Actualiser</button>}>
      <Load error={products.error} ready={!!all}>
        <div aria-live="polite">{busy ? <div><p className="mb-2 text-sm text-mute">Recherche dans les boutiques : {done} produits sur {all}</p><div className="h-1.5 overflow-hidden rounded bg-raise"><div className="h-full rounded bg-amber transition-[width]" style={{ width: `${(done / all) * 100}%` }} /></div></div>
          : <p className="text-sm text-mute">{list.length} produits vérifiés{missed > 0 && `, ${missed} sans réponse`}. {good.length ? `${good.length} ${good.length > 1 ? "laissent" : "laisse"} un bénéfice.` : "Aucun ne laisse de bénéfice en ce moment."}</p>}</div>
        {err && <Note tone="bad">{err}</Note>}
        {good.map((d) => <Good key={d.key} d={d} />)}
        {!busy && !good.length && !err && <Note>Les stocks changent tous les jours : revenez demain. En attendant, cherchez plus bas sur Leboncoin, au prix indiqué.</Note>}
        {rest.length > 0 && <Panel title="Pas intéressant en boutique aujourd'hui"><p className="mb-2 text-sm text-mute">Ces produits deviennent intéressants chez un particulier, au prix maximum indiqué. Le bouton ouvre Leboncoin à ce prix.</p><ul className="divide-y divide-line">{rest.map((d) => <Rest key={d.key} d={d} />)}</ul></Panel>}
        <p className="text-sm text-mute">Boutiques de l'Union européenne qui livrent en France, lues dans le catalogue officiel de Shopify. Les frais de port sont estimés par la boutique. Calcul avec une revente sur eBay, commissions et cotisations comprises.</p>
      </Load>
    </Page>
  );
}

function Good({ d }: { d: Deal }) {
  const o = d.offers[0], sure = d.basis === "ventes", net = o.net ?? 0;
  const q = new URLSearchParams({ p: d.key, prix: String(o.price), port: o.shipping == null ? "" : String(o.shipping), lien: o.url, chez: o.shop });
  return (
    <section className="panel p-5">
      <div className="flex items-start gap-4"><Thumb src={o.image} className="size-20" /><div className="min-w-0 flex-1"><h2 className="text-lg font-semibold text-pretty">{d.label}</h2><p className="line-clamp-2 text-sm text-mute">{o.title}</p>
        <div className="mt-2 flex flex-wrap gap-1.5">{sure ? <Tag tone="gain">Prix de revente confirmé</Tag> : <Tag tone="amber">Prix de revente à confirmer</Tag>}{net < d.goal && <Tag>Petit bénéfice</Tag>}{o.foreign && <Tag tone="amber">Version étrangère</Tag>}{o.over_budget && <Tag tone="loss">Au-dessus de votre budget</Tag>}</div></div></div>
      <dl className="mt-5 grid grid-cols-[1fr_auto_1fr] items-start gap-x-3 gap-y-4 sm:grid-cols-[1fr_auto_1fr_1fr]">
        <div><dt className="text-sm text-mute">Acheter chez {o.shop}</dt><dd className="text-2xl font-semibold tracking-tight">{eur(total(o))}</dd><dd className="text-sm text-mute">{o.shipping == null ? "port inconnu, compté dans le calcul" : o.shipping ? `dont ${eur(o.shipping)} de port` : "port compris"}</dd></div>
        <ArrowRight size={20} className="mt-7 text-mute" aria-hidden />
        <div><dt className="text-sm text-mute">Revendre sur eBay</dt><dd className="text-2xl font-semibold tracking-tight">{!sure && "≈ "}{eur(d.resale)}</dd><dd className="text-sm text-mute">{sure ? `d'après ${d.count} ventes relevées` : `prix demandé par ${d.count} boutiques`}</dd></div>
        <div className="col-span-3 border-t border-line pt-4 sm:col-span-1 sm:border-0 sm:pt-0"><dt className="text-sm text-mute">{sure ? "Il vous reste" : "Il vous resterait"}</dt><dd className="text-3xl font-semibold tracking-tight text-gain">{eur(net)}</dd><dd className="text-sm text-mute">après tous les frais</dd></div>
      </dl>
      {!sure && <p className="mt-4 text-sm">Avant d'acheter, regardez à combien il se vend vraiment : une boutique demande souvent plus qu'un particulier n'obtient.</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        {!sure && <a className="btn btn-main" href={d.links.sold} target="_blank" rel="noreferrer">1. Voir les ventes eBay <ExternalLink size={14} /></a>}
        <Link className={`btn ${sure ? "btn-main" : ""}`} href={`/analyse/?${q}`}>{sure ? "Décider de l'achat" : "2. Confirmer le prix"}</Link>
        <a className="btn" href={o.url} target="_blank" rel="noreferrer">{sure ? "" : "3. "}Acheter chez {o.shop} <ExternalLink size={14} /></a>
      </div>
      {d.offers.length > 1 && <details className="mt-4 text-sm"><summary className="cursor-pointer text-mute">Comparer les {d.offers.length} boutiques</summary><ul className="mt-2 divide-y divide-line">{d.offers.map((x) => <li key={x.url} className="flex items-center justify-between gap-3 py-2"><a className="min-w-0 truncate underline" href={x.url} target="_blank" rel="noreferrer">{x.shop}</a><span className="shrink-0">{eur(x.price)} <span className="text-mute">+ {x.shipping == null ? "port inconnu" : `${eur(x.shipping)} de port`}</span></span></li>)}</ul></details>}
    </section>
  );
}

function Rest({ d }: { d: Deal }) {
  const o = d.offers[0], max = d.max_total ?? 0;
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3"><div className="min-w-0 flex-1 basis-56"><Link href={`/analyse/?p=${d.key}`} className="font-medium hover:text-amber">{d.label}</Link>
      <p className="text-sm text-mute">{o ? <>En boutique <a className="underline" href={o.url} target="_blank" rel="noreferrer">{eur(total(o))} chez {o.shop}</a></> : "Aucune boutique n'en a"}{d.resale != null ? `, revente ${d.basis === "ventes" ? "" : "estimée "}${eur(d.resale)}` : ", revente inconnue"}</p></div>
      {max >= 5 ? <a className="btn" href={d.links.leboncoin} target="_blank" rel="noreferrer">Leboncoin à {eur(Math.floor(max))} max <ExternalLink size={14} /></a> : d.resale != null ? <span className="text-sm text-mute">Se revend trop peu cher</span> : <Link className="btn" href={`/analyse/?p=${d.key}`}>Entrer un prix</Link>}</li>
  );
}
