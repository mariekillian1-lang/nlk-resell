"use client";
import { useState } from "react";
import { OppCard } from "@/components/opps";
import { Empty, Field, Load, Page } from "@/components/ui";
import { useData } from "@/lib/api";
import { CONF, OPP, SRC } from "@/lib/format";
import type { Category, Opp } from "@/lib/types";

export default function Opportunities() {
  const [f, setF] = useState<Record<string, string>>({ status: "" });
  const q = new URLSearchParams(Object.entries(f).filter(([k, v]) => k === "status" || v));
  const { data, error } = useData<Opp[]>(`/opportunities?${q}`, 60000);
  const cats = useData<{ categories: Category[] }>("/settings");
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const sel = (k: string, label: string, opts: [string, string][], all?: string) => <Field label={label}><select className="field" value={f[k] ?? ""} onChange={set(k)}>{all && <option value="">{all}</option>}{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>;
  const nb = (k: string, label: string) => <Field label={label}><input className="field" type="number" min="0" inputMode="decimal" value={f[k] ?? ""} onChange={set(k)} /></Field>;
  return (
    <Page title="Historique" intro="Toutes les annonces analysées, de la meilleure à la moins intéressante.">
      <div className="panel grid grid-cols-2 gap-3 p-4 md:grid-cols-4">
        {sel("status", "Statut", [...Object.entries(OPP), ["", "Tous"]])}{nb("min_net", "Bénéfice minimum (€)")}{nb("max_price", "Prix d'achat maximum (€)")}{nb("min_score", "Score minimum")}
        {sel("category", "Catégorie", cats.data?.categories.map((c) => [c.slug, c.label]) ?? [], "Toutes")}{sel("source", "Plateforme", Object.entries(SRC), "Toutes")}
        {sel("condition", "État", [["neuf", "Neuf"], ["occasion", "Occasion"], ["inconnu", "Inconnu"]], "Tous")}{sel("confidence", "Confiance minimum", Object.entries(CONF).filter(([k]) => k !== "insuffisant"), "Toutes")}
      </div>
      <Load error={error} ready={!!data}>{data?.length ? <div className="grid gap-4 xl:grid-cols-2">{data.map((o) => <OppCard key={o.id} o={o} />)}</div> : <Empty title="Aucune opportunité avec ces filtres">Une annonce devient une opportunité lorsqu'elle correspond à un objet suivi et laisse un bénéfice net suffisant.</Empty>}</Load>
    </Page>
  );
}
