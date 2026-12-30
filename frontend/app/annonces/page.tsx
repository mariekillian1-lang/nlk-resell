"use client";
import { Copy, ExternalLink } from "lucide-react";
import { useState } from "react";
import { Empty, Field, Load, Note, Page, Panel, useAction } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { num, STEP } from "@/lib/format";
import type { Draft, FieldDef, Item, ItemFull } from "@/lib/types";

type Plat = { key: string; label: string; url: string };

export default function Annonces() {
  const items = useData<Item[]>("/items"), plats = useData<Plat[]>("/sell-platforms"), ch = useData<{ channels: Record<string, FieldDef[]> }>("/notifications");
  const ready = items.data?.filter((i) => ["recu", "a_photographier", "pret", "en_vente"].includes(i.status)) ?? [];
  const [id, setId] = useState<number | null>(null), [plat, setPlat] = useState("ebay");
  const cur = ready.find((i) => i.id === id) ?? ready[0];
  const full = useData<ItemFull>(cur ? `/items/${cur.id}` : null), act = useAction();
  const d = full.data?.id === cur?.id ? full.data?.drafts.find((x) => x.platform === plat) : undefined;
  const make = (ai: boolean) => act.run(async () => { await api(`/items/${cur.id}/draft`, "POST", { platform: plat, ai }); await full.reload(); });
  return (
    <Page title="Mettre en vente" intro="L'application prépare le texte, vous le publiez sur la plateforme. Aucune publication automatique n'est branchée.">
      <Load error={items.error ?? plats.error} ready={!!items.data && !!plats.data}>{!plats.data ? null : !cur ? <Empty title="Aucun objet à mettre en vente">Les objets reçus apparaissent ici.</Empty> : <>
        <Panel><div className="grid gap-4 sm:grid-cols-2"><Field label="Objet"><select className="field" value={cur.id} onChange={(e) => setId(Number(e.target.value))}>{ready.map((i) => <option key={i.id} value={i.id}>{i.title} ({STEP[i.status]})</option>)}</select></Field><Field label="Plateforme"><select className="field" value={plat} onChange={(e) => setPlat(e.target.value)}>{plats.data.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}</select></Field></div>
          <div className="mt-4 flex flex-wrap gap-2"><button className="btn btn-main" disabled={act.busy} onClick={() => make(false)}>{d ? "Refaire avec le modèle" : "Préparer l'annonce"}</button>{ch.data?.channels.claude.every((f) => f.set) && <button className="btn" disabled={act.busy} onClick={() => make(true)}>{act.busy ? "Rédaction…" : "Rédiger avec Claude (payant)"}</button>}</div>
          {act.error && <div className="mt-3"><Note tone="bad">{act.error}</Note></div>}</Panel>
        {d && <DraftEditor key={`${cur.id}${plat}${d.title}${d.engine}`} d={d} item={cur.id} plat={plats.data.find((p) => p.key === plat)!} />}</>}</Load>
    </Page>
  );
}

function DraftEditor({ d, item, plat }: { d: Draft; item: number; plat: Plat }) {
  const [t, setT] = useState(d.title), [x, setX] = useState(d.description), [p, setP] = useState(d.price == null ? "" : String(d.price).replace(".", ","));
  const [ok, setOk] = useState(""), act = useAction();
  const copy = (v: string, what: string) => navigator.clipboard.writeText(v).then(() => setOk(`${what} copié`), () => setOk("Copie refusée par le navigateur"));
  return (
    <Panel title={`Annonce ${plat.label}`} aside={<span role="status" className="text-sm text-gain">{ok}</span>}><div className="space-y-4">
      {!!d.missing.length && <Note tone="warn">À compléter avant de publier : {d.missing.join(", ")}.</Note>}
      <Field label={`Titre (${t.length} caractères)`}><input className="field" value={t} onChange={(e) => setT(e.target.value)} /></Field><Field label="Description"><textarea className="field" rows={10} value={x} onChange={(e) => setX(e.target.value)} /></Field>
      <Field label="Prix (€)" hint={d.price == null ? "Prix de revente inconnu : fixez le prix vous-même" : "Médiane de vos ventes relevées"}><input className="field max-w-40" inputMode="decimal" value={p} onChange={(e) => setP(e.target.value)} /></Field>
      {!!d.keywords.length && <p className="text-sm text-mute">Mots-clés : {d.keywords.join(", ")}</p>}{act.error && <Note tone="bad">{act.error}</Note>}
      <div className="flex flex-wrap gap-2"><button className="btn" onClick={() => copy(t, "Titre")}><Copy size={15} />Copier le titre</button><button className="btn" onClick={() => copy(x, "Texte")}><Copy size={15} />Copier le texte</button><button className="btn" disabled={act.busy} onClick={() => act.run(async () => { const n = num(p); if (n === undefined) throw new ApiError("Prix invalide", 0); await api(`/items/${item}/draft/${plat.key}`, "PUT", { title: t, description: x, price: n }); setOk("Enregistré"); })}>Enregistrer</button><a className="btn btn-main" href={plat.url} target="_blank" rel="noreferrer">Publier sur {plat.label} <ExternalLink size={15} /></a></div></div></Panel>
  );
}
