"use client";
import { Field, Form, Load, Page, Panel, Stat } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { eur, num, time } from "@/lib/format";
import type { Budget, Dash } from "@/lib/types";

const KIND: Record<string, string> = { apport: "Apport", retrait: "Retrait", achat: "Achat", vente: "Vente", frais_vente: "Frais de vente", charges: "Cotisations", depense: "Dépense", correction: "Correction" };
type E = { id: number; at: string; kind: string; amount: number; note: string | null };

export default function Finances() {
  const l = useData<{ budget: Budget; entries: E[] }>("/ledger"), d = useData<Dash>("/dashboard");
  return (
    <Page title="Finances" intro="Livre de caisse en ajout seul : une correction s'ajoute, elle n'efface jamais une écriture.">
      <Load error={l.error} ready={!!l.data}>{l.data && <>
        <Panel><dl className="grid grid-cols-2 gap-5 lg:grid-cols-4"><Stat label="En caisse" value={eur(l.data.budget.cash)} /><Stat label="Réserve de sécurité" value={eur(l.data.budget.reserve)} /><Stat label="Achats validés non payés" value={eur(l.data.budget.committed)} /><Stat label="Disponible" value={eur(Math.max(0, l.data.budget.available))} />
          {d.data && <><Stat label="Chiffre d'affaires" value={eur(d.data.revenue)} /><Stat label="Bénéfice net des ventes" value={eur(d.data.realised)} tone={d.data.realised > 0 ? "gain" : d.data.realised < 0 ? "loss" : undefined} /><Stat label="Dépenses générales" value={eur(d.data.overheads)} /><Stat label="Résultat" value={eur(d.data.realised - d.data.overheads)} sub="bénéfices moins dépenses" /></>}</dl></Panel>
        <div className="grid gap-6 lg:grid-cols-[1fr_2fr]"><Panel title="Nouvelle écriture" className="self-start"><Form label="Enregistrer" onSubmit={async (f) => { const n = num(f.get("amount")); if (!n) throw new ApiError("Montant invalide", 0); await api("/ledger", "POST", { kind: f.get("kind"), amount: n, note: f.get("note") }); l.reload(); d.reload(); }}>
          <Field label="Type"><select className="field" name="kind"><option value="apport">Apport</option><option value="retrait">Retrait</option><option value="depense">Dépense générale</option></select></Field><Field label="Montant (€)"><input className="field" name="amount" inputMode="decimal" required /></Field><Field label="Motif"><input className="field" name="note" required minLength={2} /></Field></Form></Panel>
          <Panel title="Écritures"><ul className="divide-y divide-line text-sm">{l.data.entries.map((e) => <li key={e.id} className="flex items-center justify-between gap-4 py-2.5"><div className="min-w-0"><p className="font-medium">{KIND[e.kind]}</p><p className="truncate text-mute">{time(e.at)}{e.note && `, ${e.note}`}</p></div><span className={`shrink-0 font-semibold ${e.amount > 0 ? "text-gain" : ""}`}>{e.amount > 0 && "+"}{eur(e.amount)}</span></li>)}</ul></Panel></div></>}</Load>
    </Page>
  );
}
