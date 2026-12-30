"use client";
import { Bars, Line } from "@/components/charts";
import { Field, Form, Load, Page, Panel, Stat } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { eur, num, time } from "@/lib/format";
import type { Budget, Dash } from "@/lib/types";

const KIND: Record<string, string> = { apport: "Apport", retrait: "Retrait", achat: "Achat", vente: "Vente", frais_vente: "Frais de vente", charges: "Cotisations", depense: "Dépense", correction: "Correction" };
type E = { id: number; at: string; kind: string; amount: number; note: string | null };

export default function Finances() {
  const l = useData<{ budget: Budget; entries: E[] }>("/ledger"), d = useData<Dash>("/dashboard");
  return (
    <Page title="Argent" intro="Livre de caisse en ajout seul : une correction s'ajoute, elle n'efface jamais une écriture.">
      <Load error={l.error} ready={!!l.data}>{l.data && <>
        <Panel><dl className="grid grid-cols-2 gap-5 lg:grid-cols-4"><Stat label="En caisse" value={eur(l.data.budget.cash)} /><Stat label="Réserve de sécurité" value={eur(l.data.budget.reserve)} /><Stat label="Achats validés non payés" value={eur(l.data.budget.committed)} /><Stat label="Disponible" value={eur(Math.max(0, l.data.budget.available))} />
          {d.data && <><Stat label="Chiffre d'affaires" value={eur(d.data.revenue)} /><Stat label="Bénéfice net des ventes" value={eur(d.data.realised)} tone={d.data.realised > 0 ? "gain" : d.data.realised < 0 ? "loss" : undefined} /><Stat label="Dépenses générales" value={eur(d.data.overheads)} /><Stat label="Résultat" value={eur(d.data.realised - d.data.overheads)} sub="bénéfices moins dépenses" /></>}</dl></Panel>
        <div className="grid gap-6 lg:grid-cols-[1fr_2fr]"><Panel title="Nouvelle écriture" className="self-start"><Form label="Enregistrer" onSubmit={async (f) => { const n = num(f.get("amount")); if (!n) throw new ApiError("Montant invalide", 0); await api("/ledger", "POST", { kind: f.get("kind"), amount: n, note: f.get("note") }); l.reload(); d.reload(); }}>
          <Field label="Type"><select className="field" name="kind"><option value="apport">Apport</option><option value="retrait">Retrait</option><option value="depense">Dépense générale</option></select></Field><Field label="Montant (€)"><input className="field" name="amount" inputMode="decimal" required /></Field><Field label="Motif"><input className="field" name="note" required minLength={2} /></Field></Form></Panel>
          <Panel title="Écritures"><ul className="divide-y divide-line text-sm">{l.data.entries.map((e) => <li key={e.id} className="flex items-center justify-between gap-4 py-2.5"><div className="min-w-0"><p className="font-medium">{KIND[e.kind]}</p><p className="truncate text-mute">{time(e.at)}{e.note && `, ${e.note}`}</p></div><span className={`shrink-0 font-semibold ${e.amount > 0 ? "text-gain" : ""}`}>{e.amount > 0 && "+"}{eur(e.amount)}</span></li>)}</ul></Panel></div>
        {d.data && <Stats d={d.data} />}</>}</Load>
    </Page>
  );
}

function Stats({ d }: { d: Dash }) {
  return (
    <>
      <Panel title="Activité"><dl className="grid grid-cols-2 gap-5 lg:grid-cols-4"><Stat label="Capital investi" value={eur(d.invested)} sub="depuis le début" /><Stat label="Capital immobilisé" value={eur(d.locked)} sub={`${d.in_stock} en stock`} /><Stat label="Dépenses" value={eur(d.spent)} sub="achats, frais et charges" /><Stat label="Bénéfices estimés" value={eur(d.expected)} sub="sur les objets non vendus" /><Stat label="Produits achetés" value={d.bought} /><Stat label="Produits vendus" value={d.sold} /><Stat label="Annonces analysées" value={d.detected} sub={`${d.pending} à valider`} /></dl></Panel>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Évolution du capital"><Line points={d.capital} label="Trésorerie" /></Panel>
        <Panel title="Bénéfices cumulés"><Line points={d.profits} label="Bénéfices cumulés" /></Panel>
        <Panel title="Achats par catégorie"><Bars rows={d.by_category.map((r) => ({ label: r.label, value: r.value, sub: `${r.n} objet${r.n > 1 ? "s" : ""}` }))} /></Panel>
        <Panel title="Bénéfice par source d'achat"><Bars rows={d.by_source.map((r) => ({ label: r.label, value: r.value, sub: `${r.n} vente${r.n > 1 ? "s" : ""}` }))} /></Panel>
      </div>
      <Panel title="Rentabilité moyenne par produit vendu"><dl className="grid gap-5 sm:grid-cols-3"><Stat label="Bénéfice net réel" value={d.gap.avg_net == null ? "Pas encore de vente" : eur(d.gap.avg_net)} /><Stat label="Bénéfice estimé à l'achat" value={d.gap.avg_est == null ? "Pas encore de vente" : eur(d.gap.avg_est)} /><Stat label="Écart moyen" value={d.gap.avg_gap == null ? "Pas encore de vente" : eur(d.gap.avg_gap)} sub="réel moins estimé" /></dl></Panel>
    </>
  );
}
