"use client";
import { ExternalLink, Trash2 } from "lucide-react";
import { type ReactNode, useState } from "react";
import { api, ApiError, useData } from "@/lib/api";
import { day, eur, num, STEP, today } from "@/lib/format";
import type { Item, ItemFull } from "@/lib/types";
import { Dialog, Empty, Field, Form, Load, Note, Tag, Thumb, useAction } from "./ui";

type Def = [keyof Item, string, "money" | "date" | "text" | "url" | "area", string?];
const F: Record<string, Def> = Object.fromEntries(([
  ["paid_price", "Prix réellement payé (€)", "money"], ["paid_shipping", "Livraison payée (€)", "money"], ["other_costs", "Autres frais (€)", "money"],
  ["purchased_on", "Date d'achat", "date"], ["tracking_in", "Numéro de suivi", "text"], ["received_state", "État constaté", "text", "Exemple : très bon état, testé"],
  ["notes", "Accessoires fournis et défauts", "area"], ["sale_platform", "Plateforme de vente", "text"], ["sale_url", "Lien de votre annonce", "url"],
  ["listed_on", "Mis en vente le", "date"], ["sale_price", "Prix de vente (€)", "money"], ["sale_shipping", "Port payé par l'acheteur (€)", "money"],
  ["sale_fees", "Frais de plateforme (€)", "money", "Vide : barème eBay pro. Obligatoire pour les autres plateformes."],
  ["ship_out_paid", "Votre coût d'envoi (€)", "money", "Vide : valeur des paramètres"], ["packaging_paid", "Emballage (€)", "money", "Vide : valeur des paramètres"],
  ["social_charges", "Cotisations sociales (€)", "money", "Vide : taux des paramètres"], ["sold_on", "Date de vente", "date"],
  ["tracking_out", "Suivi de l'envoi", "text"], ["refund", "Montant remboursé (€)", "money"],
] as Def[]).map((d) => [d[0], d]));
const BUY = ["paid_price", "paid_shipping", "other_costs", "purchased_on"], SELL = ["sale_platform", "sale_price", "sale_shipping", "sale_fees", "ship_out_paid", "packaging_paid", "social_charges", "sold_on"];
const NEED: Record<string, string[]> = { commande: BUY, en_livraison: ["tracking_in"], recu: ["received_state", "notes"], pret: ["received_state", "notes"], en_vente: ["sale_platform", "sale_url", "listed_on"], vendu: SELL, expedie: ["tracking_out"], annule: ["refund"] };

function collect(f: FormData, keys: string[]) {
  const out: Record<string, unknown> = {};
  for (const k of keys) {
    const [, label, kind] = F[k], v = f.get(k);
    if (kind === "money") {
      const n = num(v);
      if (n === undefined) throw new ApiError(`Montant invalide pour « ${label} »`, 0);
      out[k] = n;
    } else out[k] = String(v ?? "").trim() || null;
  }
  return out;
}

function Inputs({ keys, item }: { keys: string[]; item: Item }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {keys.map((k) => {
        const [name, label, kind, hint] = F[k];
        const v = item[name] ?? (name === "sale_platform" ? "eBay" : name === "purchased_on" || name === "sold_on" || name === "listed_on" ? today() : "");
        const p = { name, className: "field", defaultValue: kind === "money" ? String(v).replace(".", ",") : String(v) };
        return (
          <div key={k} className={kind === "area" ? "sm:col-span-2" : ""}>
            <Field label={label} hint={hint}>
              {kind === "area" ? <textarea {...p} rows={3} /> : <input {...p} type={kind === "date" ? "date" : kind === "url" ? "url" : "text"} inputMode={kind === "money" ? "decimal" : undefined} required={(name === "paid_price" || name === "sale_price") && NEED.vendu.concat(NEED.commande).includes(k)} />}
            </Field>
          </div>
        );
      })}
    </div>
  );
}

async function shrink(file: File): Promise<Blob> {
  const img = await createImageBitmap(file), k = Math.min(1, 1600 / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
  c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
  return new Promise((ok, no) => c.toBlob((b) => (b ? ok(b) : no(new Error("Image illisible"))), "image/jpeg", 0.85));
}

export function ItemDialog({ id, onClose, onChange }: { id: number | null; onClose: () => void; onChange: () => void }) {
  const { data: raw, error, reload } = useData<ItemFull>(id ? `/items/${id}` : null);
  const i = raw?.id === id ? raw : null;
  const [to, setTo] = useState<string | null>(null);
  const [edit, setEdit] = useState(false);
  const act = useAction();
  const refresh = async () => { setTo(null); setEdit(false); await reload(); onChange(); };
  const sold = !!i && ["vendu", "expedie", "termine"].includes(i.status);
  const editable = !i ? [] : [...(i.status === "achat_valide" ? [] : BUY), "tracking_in", "received_state", "notes", ...(sold ? SELL : []), ...(i.status === "annule" ? ["refund"] : [])];
  return (
    <Dialog open={!!id} onClose={() => { setTo(null); setEdit(false); act.setError(null); onClose(); }} title={i?.title ?? "Objet"}>
      <Load error={error} ready={!!i}>{i && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2 text-sm text-mute"><Tag tone="amber">{STEP[i.status]}</Tag>{i.source}
            {i.source_url && <a className="inline-flex items-center gap-1 text-text underline" href={i.source_url} target="_blank" rel="noreferrer">Annonce d'achat <ExternalLink size={13} /></a>}</div>
          {i.status === "achat_valide" && <Note>{eur(i.committed)} réservés. Achetez sur le site du vendeur, puis passez à « Commandé » avec le montant réel.</Note>}
          {i.real_net != null && <Note tone={i.real_net >= 0 ? "good" : "bad"}>Bénéfice net réel : {eur(i.real_net)}{i.est_net != null && ` (estimé : ${eur(i.est_net)}, écart : ${eur(i.real_net - i.est_net)})`}</Note>}
          {!!i.next.length && (
            <div><p className="mb-2 text-sm font-medium">Étape suivante</p>
              <div className="flex flex-wrap gap-2">{i.next.map((n) => <button key={n} type="button" aria-pressed={to === n} className={`btn ${to === n ? "border-amber text-amber" : ""} ${n === "annule" ? "btn-bad" : ""}`} onClick={() => { setTo(n); setEdit(false); }}>{sold && n === "en_vente" ? "Vente annulée ou retour" : STEP[n]}</button>)}</div>
            </div>
          )}
          {to && <Form key={to} label={`Confirmer : ${STEP[to]}`} onSubmit={async (f) => { const back = sold && to === "en_vente"; await api(`/items/${i.id}`, "PATCH", { to, ...(back ? {} : collect(f, NEED[to] ?? [])) }); await refresh(); }}>{!(sold && to === "en_vente") && <Inputs keys={NEED[to] ?? []} item={i} />}</Form>}
          <div><p className="mb-2 text-sm font-medium">Photos de l'objet réel</p>
            <div className="flex flex-wrap gap-2">
              {i.photos.map((p) => <div key={p} className="relative"><img src={`/api/photos/${p}`} alt="Photo de l'objet" className="size-24 rounded-lg object-cover" /><button aria-label="Supprimer la photo" className="absolute top-1 right-1 cursor-pointer rounded bg-ink/80 p-1.5 hover:text-loss" onClick={() => act.run(async () => { await api(`/photos/${p}`, "DELETE"); await refresh(); })}><Trash2 size={14} /></button></div>)}
              {i.photos.length < 10 && <label className="grid size-24 cursor-pointer place-items-center rounded-lg border border-dashed border-line p-2 text-center text-xs text-mute focus-within:border-amber hover:border-amber">{act.busy ? "Envoi…" : "Ajouter"}<input type="file" accept="image/*" multiple className="sr-only" onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ""; act.run(async () => { for (const x of files) { const f = new FormData(); f.append("file", await shrink(x), "photo.jpg"); await api(`/items/${i.id}/photos`, "POST", f); } await refresh(); }); }} /></label>}
            </div>{act.error && <div className="mt-2"><Note tone="bad">{act.error}</Note></div>}
          </div>
          <div><button type="button" className="cursor-pointer text-sm underline" aria-expanded={edit} onClick={() => { setEdit(!edit); setTo(null); }}>Corriger les informations</button>
            {edit && <div className="mt-3"><Form label="Enregistrer" onSubmit={async (f) => { await api(`/items/${i.id}`, "PATCH", collect(f, editable)); await refresh(); }}><Inputs keys={editable} item={i} /></Form></div>}</div>
          <div><p className="mb-1 text-sm font-medium">Historique</p><ol className="text-sm text-mute">{i.events.map((e) => <li key={e.at}>{day(e.at)} : {STEP[e.to_status]}</li>)}</ol></div>
        </div>
      )}</Load>
    </Dialog>
  );
}

export function ItemBoard({ steps, empty, items, error, reload }: { steps: string[]; empty: ReactNode; items: Item[] | null; error: string | null; reload: () => void }) {
  const [id, setId] = useState<number | null>(null);
  const shown = items?.filter((i) => steps.includes(i.status)) ?? [];
  return (
    <Load error={error} ready={!!items}>
      {!shown.length && <Empty title="Rien ici pour le moment">{empty}</Empty>}
      {steps.map((s) => {
        const list = shown.filter((i) => i.status === s);
        return !!list.length && (
          <section key={s}><h2 className="mb-2 font-semibold">{STEP[s]} <span className="font-normal text-mute">{list.length}</span></h2>
            <ul className="panel divide-y divide-line">{list.map((i) => (
              <li key={i.id}><button className="flex w-full cursor-pointer items-center gap-4 p-3 text-left hover:bg-raise sm:p-4" onClick={() => setId(i.id)}>
                <Thumb src={i.photo_id ? `/api/photos/${i.photo_id}` : null} className="size-14" />
                <span className="min-w-0 flex-1"><span className="line-clamp-2 font-medium">{i.title}</span><span className="block truncate text-sm text-mute">{i.category_label}, {i.source}{i.tracking_in && i.status === "en_livraison" ? `, suivi ${i.tracking_in}` : ""}</span></span>
                <span className="shrink-0 text-right text-sm">
                  <span className="block font-semibold">{eur(i.sale_price ?? (i.paid_price != null ? i.paid_price + (i.paid_shipping ?? 0) + i.other_costs : i.committed))}</span>
                  {i.real_net != null ? <span className={i.real_net >= 0 ? "text-gain" : "text-loss"}>{eur(i.real_net)} nets</span> : i.est_net != null && <span className="text-mute">net estimé {eur(i.est_net)}</span>}
                </span></button></li>
            ))}</ul></section>
        );
      })}
      <ItemDialog id={id} onClose={() => setId(null)} onChange={reload} />
    </Load>
  );
}
