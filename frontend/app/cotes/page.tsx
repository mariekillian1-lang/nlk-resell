"use client";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Dialog, Empty, Field, Form, Load, Page, Panel, Stat, Tag } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { day, eur, num, today } from "@/lib/format";
import type { Category, Ref } from "@/lib/types";

export default function Cotes() {
  const { data, error, reload } = useData<Ref[]>("/refs");
  const cats = useData<{ categories: Category[] }>("/settings").data?.categories ?? [];
  const [edit, setEdit] = useState<Ref | "new" | null>(null), [price, setPrice] = useState<Ref | null>(null);
  return (
    <Page title="Cotes" intro="La valeur de revente des produits que vous visez, fondée uniquement sur des ventes que vous avez constatées. Sans cote, aucune estimation." action={<button className="btn btn-main" onClick={() => setEdit("new")}><Plus size={16} />Nouvelle cote</button>}>
      <Load error={error} ready={!!data}>{data?.length ? data.map((r) => { const v = r.valuation; return (
        <Panel key={r.id} title={r.label} aside={<div className="flex gap-2"><button className="btn" onClick={() => setPrice(r)}>Ajouter un prix</button><button className="btn" aria-label={`Modifier ${r.label}`} onClick={() => setEdit(r)}><Pencil size={15} /></button></div>}>
          <p className="-mt-2 mb-4 flex flex-wrap gap-1.5 text-sm"><Tag>{cats.find((c) => c.slug === r.category)?.label ?? r.category}</Tag>{r.include.map((k) => <Tag key={k} tone="gain">{k.replaceAll("|", " ou ")}</Tag>)}{r.exclude.map((k) => <Tag key={k} tone="loss">sauf {k}</Tag>)}</p>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4"><Stat label="Revente médiane" value={eur(v.resale)} /><Stat label="Scénario prudent" value={eur(v.low)} /><Stat label="Ventes sur 180 jours" value={v.sold} sub={v.sold < 2 ? "2 au minimum pour alerter" : v.sold < 4 ? "4 pour être « fiable »" : undefined} /><Stat label="Temps de vente" value={v.days_to_sell == null ? "Inconnu" : `${v.days_to_sell} jours`} /></dl>
          {!!r.prices.length && <details className="mt-4 text-sm"><summary className="cursor-pointer text-mute">{r.prices.length} prix relevé{r.prices.length > 1 ? "s" : ""}</summary><ul className="mt-2">{r.prices.map((p) => <li key={p.id} className="flex items-center gap-3 border-b border-line py-2 last:border-0"><span className="w-28 text-mute">{day(p.observed_on)}</span><span className="min-w-0 flex-1 truncate">{p.source}{p.kind === "affiche" && " (affiché)"}</span><span className="font-medium">{eur(p.price)}</span>{p.item_id ? <span className="w-8" /> : <button aria-label="Supprimer ce prix" className="cursor-pointer p-2 text-mute hover:text-loss" onClick={() => api(`/ref-prices/${p.id}`, "DELETE").then(reload)}><Trash2 size={14} /></button>}</li>)}</ul></details>}
        </Panel>); }) : <Empty title="Aucune cote">Choisissez un produit que vous connaissez, relevez 4 à 8 ventes réellement conclues, puis enregistrez-les ici.</Empty>}</Load>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={edit === "new" ? "Nouvelle cote" : "Modifier la cote"}>{edit && <RefForm r={edit === "new" ? null : edit} cats={cats} done={() => { setEdit(null); reload(); }} />}</Dialog>
      <Dialog open={!!price} onClose={() => setPrice(null)} title={`Prix relevé : ${price?.label ?? ""}`}>{price && <Form label="Ajouter" onSubmit={async (f) => {
        const n = num(f.get("price")); if (!n) throw new ApiError("Prix invalide", 0);
        await api(`/refs/${price.id}/prices`, "POST", { kind: f.get("kind"), price: n, source: f.get("source"), observed_on: f.get("observed_on"), days_to_sell: f.get("days") ? Number(f.get("days")) : null }); setPrice(null); reload(); }}>
        <Field label="Type" hint="Seules les ventes conclues servent à l'estimation"><select className="field" name="kind"><option value="vendu">Vente conclue</option><option value="affiche">Prix affiché (indicatif)</option></select></Field>
        <div className="grid grid-cols-2 gap-4"><Field label="Prix (€)"><input className="field" name="price" inputMode="decimal" required /></Field><Field label="Date"><input className="field" name="observed_on" type="date" max={today()} defaultValue={today()} required /></Field></div>
        <Field label="Source" hint="D'où vient ce prix ?"><input className="field" name="source" required minLength={2} placeholder="Exemple : vente entre particuliers" /></Field><Field label="Jours pour vendre" hint="Vide si inconnu"><input className="field" name="days" type="number" min={0} /></Field></Form>}</Dialog>
    </Page>
  );
}

function RefForm({ r, cats, done }: { r: Ref | null; cats: Category[]; done: () => void }) {
  const list = (v: FormDataEntryValue | null) => String(v ?? "").split(",").map((s) => s.trim()).filter(Boolean);
  return (
    <Form label="Enregistrer" extra={r && <button type="button" className="btn btn-bad" onClick={() => confirm("Archiver cette cote ? Elle ne servira plus aux recherches.") && api(`/refs/${r.id}`, "DELETE").then(done)}>Archiver</button>} onSubmit={async (f) => {
      await api(r ? `/refs/${r.id}` : "/refs", r ? "PUT" : "POST", { label: f.get("label"), brand: f.get("brand") || null, model: f.get("model") || null, category: f.get("category"), condition: f.get("condition"), include: list(f.get("include")), exclude: list(f.get("exclude")) }); done(); }}>
      <Field label="Produit"><input className="field" name="label" defaultValue={r?.label} required minLength={2} placeholder="Nintendo Switch OLED" /></Field>
      <div className="grid grid-cols-2 gap-4"><Field label="Marque"><input className="field" name="brand" defaultValue={r?.brand ?? ""} /></Field><Field label="Référence"><input className="field" name="model" defaultValue={r?.model ?? ""} /></Field>
        <Field label="Catégorie"><select className="field" name="category" defaultValue={r?.category}>{cats.map((c) => <option key={c.slug} value={c.slug}>{c.label}</option>)}</select></Field><Field label="État concerné"><select className="field" name="condition" defaultValue={r?.condition ?? "tous"}><option value="tous">Tous</option><option value="occasion">Occasion</option><option value="neuf">Neuf</option></select></Field></div>
      <Field label="Mots obligatoires, séparés par des virgules" hint="« | » veut dire « ou ». Exemple : switch, oled|modèle oled"><input className="field" name="include" defaultValue={r?.include.join(", ")} required /></Field>
      <Field label="Mots interdits" hint="Pour écarter accessoires et lots. Exemple : coque, manette, jeu"><input className="field" name="exclude" defaultValue={r?.exclude.join(", ")} /></Field>
    </Form>
  );
}
