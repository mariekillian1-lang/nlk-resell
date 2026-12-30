"use client";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Dialog, Empty, Field, Form, Load, Page, Panel, PriceList, Stat, Tag } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { day, eur, today } from "@/lib/format";
import type { Category, Ref } from "@/lib/types";

export default function Cotes() {
  const { data, error, reload } = useData<Ref[]>("/refs");
  const cats = useData<{ categories: Category[] }>("/settings").data?.categories ?? [];
  const [edit, setEdit] = useState<Ref | "new" | null>(null), [price, setPrice] = useState<Ref | null>(null);
  return (
    <Page title="Prix de revente" intro="Les objets que vous visez et à combien ils se vendent vraiment. C'est ce qui permet de repérer les bonnes affaires." action={<button className="btn btn-main" onClick={() => setEdit("new")}><Plus size={16} />Ajouter un objet</button>}>
      <Load error={error} ready={!!data}>{data?.length ? data.map((r) => { const v = r.valuation; return (
        <Panel key={r.id} title={r.label} aside={<div className="flex gap-2"><button className="btn" onClick={() => setPrice(r)}>Ajouter des prix</button><button className="btn" aria-label={`Modifier ${r.label}`} onClick={() => setEdit(r)}><Pencil size={15} /></button></div>}>
          <p className="-mt-2 mb-4 flex flex-wrap gap-1.5 text-sm"><Tag>{cats.find((c) => c.slug === r.category)?.label ?? r.category}</Tag>{r.include.map((k) => <Tag key={k} tone="gain">{k.replaceAll("|", " ou ")}</Tag>)}{r.exclude.map((k) => <Tag key={k} tone="loss">sauf {k}</Tag>)}</p>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4"><Stat label="Revente médiane" value={eur(v.resale)} /><Stat label="Scénario prudent" value={eur(v.low)} /><Stat label="Ventes sur 180 jours" value={v.sold} sub={v.sold < 2 ? "2 au minimum pour alerter" : v.sold < 4 ? "4 pour être « fiable »" : undefined} /><Stat label="Temps de vente" value={v.days_to_sell == null ? "Inconnu" : `${v.days_to_sell} jours`} /></dl>
          {!!r.prices.length && <details className="mt-4 text-sm"><summary className="cursor-pointer text-mute">{r.prices.length} prix relevé{r.prices.length > 1 ? "s" : ""}</summary><ul className="mt-2">{r.prices.map((p) => <li key={p.id} className="flex items-center gap-3 border-b border-line py-2 last:border-0"><span className="w-28 text-mute">{day(p.observed_on)}</span><span className="min-w-0 flex-1 truncate">{p.source}{p.kind === "affiche" && " (affiché)"}</span><span className="font-medium">{eur(p.price)}</span>{p.item_id ? <span className="w-8" /> : <button aria-label="Supprimer ce prix" className="cursor-pointer p-2 text-mute hover:text-loss" onClick={() => api(`/ref-prices/${p.id}`, "DELETE").then(reload)}><Trash2 size={14} /></button>}</li>)}</ul></details>}
        </Panel>); }) : <Empty title="Aucun objet suivi">Ajoutez un objet que vous connaissez et quelques prix auxquels il s'est vendu.</Empty>}</Load>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={edit === "new" ? "Ajouter un objet" : "Modifier l'objet"}>{edit && <RefForm r={edit === "new" ? null : edit} cats={cats} done={() => { setEdit(null); reload(); }} />}</Dialog>
      <Dialog open={!!price} onClose={() => setPrice(null)} title={price?.label ?? ""}>{price && <PriceForm r={price} done={() => { setPrice(null); reload(); }} />}</Dialog>
    </Page>
  );
}

function PriceForm({ r, done }: { r: Ref; done: () => void }) {
  const [prices, setPrices] = useState<number[]>([]);
  return (
    <Form label={prices.length > 1 ? `Enregistrer ${prices.length} prix` : "Enregistrer"} onSubmit={async (f) => {
      if (!prices.length) throw new ApiError("Ajoutez au moins un prix", 0);
      await api(`/refs/${r.id}/prices`, "POST", { kind: f.get("kind"), prices, source: f.get("source"), observed_on: f.get("observed_on"), days_to_sell: f.get("days") ? Number(f.get("days")) : null }); done(); }}>
      <PriceList value={prices} onChange={setPrices} label="Prix de vente (€)" hint="Sans les frais de port. Ajoutez-les l'un après l'autre." />
      <Field label="Trouvés où ?"><input className="field" name="source" required minLength={2} defaultValue="eBay, objets vendus" /></Field>
      <details><summary className="cursor-pointer text-sm font-medium">Plus d'options</summary><div className="mt-3 grid gap-4 sm:grid-cols-3"><Field label="Date"><input className="field" name="observed_on" type="date" max={today()} defaultValue={today()} required /></Field><Field label="Jours pour vendre" hint="Vide si inconnu"><input className="field" name="days" type="number" min={0} /></Field><Field label="Type" hint="Seules les ventes conclues comptent"><select className="field" name="kind"><option value="vendu">Vente conclue</option><option value="affiche">Prix affiché</option></select></Field></div></details>
    </Form>
  );
}

function RefForm({ r, cats, done }: { r: Ref | null; cats: Category[]; done: () => void }) {
  const [prices, setPrices] = useState<number[]>([]);
  const list = (v: FormDataEntryValue | null) => String(v ?? "").split(",").map((s) => s.trim()).filter(Boolean);
  return (
    <Form label="Enregistrer" extra={r && <button type="button" className="btn btn-bad" onClick={() => confirm("Ne plus suivre cet objet ?") && api(`/refs/${r.id}`, "DELETE").then(done)}>Ne plus suivre</button>} onSubmit={async (f) => {
      await api(r ? `/refs/${r.id}` : "/refs", r ? "PUT" : "POST", { label: f.get("label"), brand: f.get("brand") || null, model: f.get("model") || null, category: f.get("category"), condition: f.get("condition"), include: list(f.get("include")), exclude: list(f.get("exclude")), ...(r ? {} : { prices }) }); done(); }}>
      <Field label="Nom de l'objet" hint="Marque et modèle précis"><input className="field" name="label" defaultValue={r?.label} required minLength={2} placeholder="Nintendo Switch OLED" /></Field>
      <div className="grid grid-cols-2 gap-4"><Field label="Type d'objet"><select className="field" name="category" defaultValue={r?.category ?? "divers"}>{cats.map((c) => <option key={c.slug} value={c.slug}>{c.label}</option>)}</select></Field><Field label="État"><select className="field" name="condition" defaultValue={r?.condition ?? "tous"}><option value="tous">Tous</option><option value="occasion">Occasion</option><option value="neuf">Neuf</option></select></Field></div>
      {!r && <PriceList value={prices} onChange={setPrices} label="Prix auxquels il s'est vendu (€)" hint="Facultatif maintenant. Il en faut deux pour recevoir des alertes." />}
      <details><summary className="cursor-pointer text-sm font-medium">Réglages avancés</summary><div className="mt-3 space-y-4">
        <Field label="Mots obligatoires" hint="Séparés par des virgules, « | » veut dire « ou ». Vide : déduits du nom."><input className="field" name="include" defaultValue={r?.include.join(", ")} /></Field>
        <Field label="Mots interdits" hint="Pour écarter les accessoires. Exemple : coque, manette"><input className="field" name="exclude" defaultValue={r?.exclude.join(", ")} /></Field>
        <div className="grid grid-cols-2 gap-4"><Field label="Marque"><input className="field" name="brand" defaultValue={r?.brand ?? ""} /></Field><Field label="Référence"><input className="field" name="model" defaultValue={r?.model ?? ""} /></Field></div></div></details>
    </Form>
  );
}
