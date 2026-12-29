"use client";
import { Plus } from "lucide-react";
import { useState } from "react";
import { ItemBoard } from "@/components/items";
import { Dialog, Field, Form, Page } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { num, today } from "@/lib/format";
import type { Category, Item, Ref } from "@/lib/types";

export default function Achats() {
  const l = useData<Item[]>("/items"), cats = useData<{ categories: Category[] }>("/settings").data?.categories ?? [], refs = useData<Ref[]>("/refs").data ?? [];
  const [open, setOpen] = useState(false);
  const m = (f: FormData, k: string) => { const n = num(f.get(k)); if (n === undefined) throw new ApiError("Montant invalide", 0); return n; };
  return (
    <Page title="Achats" intro="De la validation à la réception." action={<button className="btn" onClick={() => setOpen(true)}><Plus size={16} />Achat hors application</button>}>
      <ItemBoard steps={["achat_valide", "commande", "en_livraison", "annule"]} items={l.data} error={l.error} reload={l.reload} empty="Les achats que vous validez apparaîtront ici." />
      <Dialog open={open} onClose={() => setOpen(false)} title="Enregistrer un achat"><Form label="Enregistrer" onSubmit={async (f) => {
        await api("/items", "POST", { title: f.get("title"), category: f.get("category"), source: f.get("source"), ref_id: f.get("ref_id") ? Number(f.get("ref_id")) : null, paid_price: m(f, "paid_price"), paid_shipping: m(f, "paid_shipping") ?? 0, purchased_on: f.get("purchased_on") || null }); setOpen(false); l.reload(); }}>
        <Field label="Produit"><input className="field" name="title" required minLength={2} /></Field>
        <div className="grid grid-cols-2 gap-4"><Field label="Prix payé (€)"><input className="field" name="paid_price" inputMode="decimal" required /></Field><Field label="Livraison (€)"><input className="field" name="paid_shipping" inputMode="decimal" /></Field><Field label="Catégorie"><select className="field" name="category">{cats.map((c) => <option key={c.slug} value={c.slug}>{c.label}</option>)}</select></Field><Field label="Source"><input className="field" name="source" required minLength={2} placeholder="Brocante" /></Field><Field label="Date"><input className="field" name="purchased_on" type="date" defaultValue={today()} /></Field><Field label="Cote liée"><select className="field" name="ref_id"><option value="">Aucune</option>{refs.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}</select></Field></div></Form></Dialog>
    </Page>
  );
}
