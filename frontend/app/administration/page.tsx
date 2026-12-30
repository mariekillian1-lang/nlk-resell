"use client";
import { Load, Note, Page, Panel, Stat, Tag } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { ago, time } from "@/lib/format";

type A = { state: { worker: string; last_tick: string | null; detail: Record<string, unknown> | null }; db_mb: number; watches: number; deliveries: { waiting: number; failed: number };
  runs: { id: number; job: string; label: string | null; status: string; started_at: string; found: number; fresh: number; qualified: number; error: string | null }[]; audit: { id: number; at: string; action: string; target: string | null; email: string | null }[] };

export default function Administration() {
  const { data: d, error } = useData<A>("/admin", 20000);
  return (
    <Page title="État du système" intro="État mesuré du système, sans promesse de disponibilité." action={<button className="btn btn-bad" onClick={() => confirm("Fermer toutes les sessions, y compris celle-ci ?") && api("/auth/logout-all", "POST").then(() => location.reload())}>Fermer toutes les sessions</button>}><Load error={error} ready={!!d}>{d && <>
      {d.state.worker !== "actif" && <Note tone="bad">{d.state.worker === "arrete" ? "Le moteur ne tourne plus : aucune recherche n'est en cours." : "Le moteur a pris du retard."}</Note>}
      <Panel><dl className="grid grid-cols-2 gap-5 lg:grid-cols-5"><Stat label="Moteur" value={{ actif: "Actif", ralenti: "Ralenti", arrete: "Arrêté" }[d.state.worker]} tone={d.state.worker === "actif" ? "gain" : "loss"} sub={`dernier cycle ${ago(d.state.last_tick)}`} /><Stat label="Surveillances actives" value={d.watches} /><Stat label="Envois en attente" value={d.deliveries.waiting} /><Stat label="Envois en échec" value={d.deliveries.failed} tone={d.deliveries.failed ? "loss" : undefined} /><Stat label="Base de données" value={`${d.db_mb.toLocaleString("fr-FR")} Mo`} sub="500 Mo gratuits chez Supabase" /></dl></Panel>
      <Panel title="Historique des tâches"><div className="overflow-x-auto"><table className="w-full min-w-[38rem] text-left text-sm"><thead className="text-mute"><tr><th className="py-2 font-medium">Début</th><th className="font-medium">Tâche</th><th className="font-medium">État</th><th className="text-right font-medium">Vues</th><th className="text-right font-medium">Nouvelles</th><th className="text-right font-medium">Retenues</th></tr></thead><tbody>{d.runs.map((r) => <tr key={r.id} className="border-t border-line align-top"><td className="py-2 whitespace-nowrap text-mute">{time(r.started_at)}</td><td className="py-2 pr-4">{r.label ?? r.job}{r.error && <p className="text-loss">{r.error}</p>}</td><td className="py-2"><Tag tone={r.status === "ok" ? "gain" : r.status === "en_cours" ? "amber" : "loss"}>{r.status.replace("_", " ")}</Tag></td><td className="py-2 text-right">{r.found}</td><td className="py-2 text-right">{r.fresh}</td><td className="py-2 text-right">{r.qualified}</td></tr>)}</tbody></table></div>{!d.runs.length && <p className="text-sm text-mute">Aucune tâche exécutée.</p>}</Panel>
      <Panel title="Journal des actions"><ul className="divide-y divide-line text-sm">{d.audit.map((a) => <li key={a.id} className="flex justify-between gap-4 py-2"><span>{a.action.replaceAll("_", " ")} <span className="text-mute">{a.target}</span></span><span className="shrink-0 text-mute">{time(a.at)}</span></li>)}</ul></Panel></>}</Load></Page>
  );
}
