"use client";
import { ExternalLink } from "lucide-react";
import { SecretForm } from "@/components/secrets";
import { Field, Form, Load, Page, Panel, Tag } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { time } from "@/lib/format";
import type { FieldDef } from "@/lib/types";

type P = { key: string; label: string; role: string; access: string; rules: string; url: string; status: "connecte" | "a_configurer" | "manuel"; why: string; fields: FieldDef[]; state: { enabled: boolean; daily_quota: number; used: number; min_interval_s: number; last_ok: string | null } | null };
const ST = { connecte: ["Connecté et fonctionnel", "gain"], a_configurer: ["Configuration ou autorisation nécessaire", "amber"], manuel: ["Non disponible, utilisation manuelle possible", "mute"] } as const;

export default function Plateformes() {
  const { data, error, reload } = useData<P[]>("/platforms", 30000);
  return (
    <Page title="Plateformes" intro="« Connecté » signifie que la dernière requête réelle a réussi, rien d'autre."><Load error={error} ready={!!data}><div className="grid gap-4 xl:grid-cols-2">{data?.map((p) => (
      <Panel key={p.key} title={p.label} aside={<Tag tone={ST[p.status][1]}>{ST[p.status][0]}</Tag>}>
        <p className="text-sm">{p.why}</p><dl className="mt-3 space-y-2 text-sm"><div><dt className="text-mute">Usage</dt><dd>{p.role}</dd></div><div><dt className="text-mute">Accès</dt><dd>{p.access}</dd></div><div><dt className="text-mute">Règles respectées</dt><dd>{p.rules}</dd></div>{p.state && <div><dt className="text-mute">Activité</dt><dd>{p.state.used} requêtes sur {p.state.daily_quota} aujourd'hui, dernier succès : {time(p.state.last_ok)}</dd></div>}</dl>
        <a className="mt-3 inline-flex items-center gap-1 text-sm underline" href={p.url} target="_blank" rel="noreferrer">Documentation ou site <ExternalLink size={13} /></a>
        {!!p.fields.length && <details className="mt-4 border-t border-line pt-3" open={p.fields.some((f) => !f.set) ? undefined : false}><summary className="cursor-pointer text-sm font-medium">Identifiants {p.fields.every((f) => f.set) ? "(enregistrés)" : "(à renseigner)"}</summary><div className="mt-3"><SecretForm fields={p.fields} done={reload} /></div></details>}
        {p.state && <details className="mt-3 border-t border-line pt-3"><summary className="cursor-pointer text-sm font-medium">Fréquence et quota</summary><div className="mt-3"><Form label="Enregistrer" onSubmit={async (f) => { await api(`/platforms/${p.key}`, "PUT", { enabled: f.get("enabled") === "on", daily_quota: Number(f.get("quota")), min_interval_s: Number(f.get("min")) * 60 }); reload(); }}><div className="grid grid-cols-2 gap-4"><Field label="Requêtes par jour"><input className="field" name="quota" type="number" min={1} defaultValue={p.state.daily_quota} required /></Field><Field label="Intervalle minimum (min)"><input className="field" name="min" type="number" min={1} defaultValue={Math.round(p.state.min_interval_s / 60)} required /></Field></div><label className="flex items-center gap-2 text-sm"><input type="checkbox" name="enabled" defaultChecked={p.state.enabled} className="size-4 accent-amber" />Source active</label></Form></div></details>}
      </Panel>))}</div></Load></Page>
  );
}
