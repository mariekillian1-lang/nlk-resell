"use client";
import Link from "next/link";
import { useState } from "react";
import { SecretForm } from "@/components/secrets";
import { Empty, Load, Note, Page, Panel, Tag, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { time } from "@/lib/format";
import type { FieldDef } from "@/lib/types";

type N = { id: number; kind: string; title: string; body: string; opportunity_id: number | null; created_at: string; read_at: string | null; deliveries: { channel: string; status: string; error: string | null }[] };

export default function Notifications() {
  const { data, error, reload } = useData<{ unread: number; channels: Record<string, FieldDef[]>; items: N[] }>("/notifications", 30000);
  return (
    <Page title="Notifications" action={!!data?.unread && <button className="btn" onClick={() => api("/notifications/read", "POST").then(reload)}>Tout marquer comme lu</button>}><Load error={error} ready={!!data}>{data && <>
      <div className="grid gap-4 lg:grid-cols-2"><Channel title="Telegram" test="telegram" fields={data.channels.telegram} reload={reload} help="Dans Telegram, écrivez à @BotFather, envoyez /newbot et copiez le jeton. Envoyez ensuite un message à votre bot ; votre chat id s'obtient auprès de @userinfobot." /><Channel title="E-mail" test="email" fields={data.channels.smtp} reload={reload} help="Avec Gmail : smtp.gmail.com, port 465, et un mot de passe d'application (jamais votre mot de passe habituel). L'hébergement gratuit Render bloque l'envoi d'e-mails : utilisez-y Telegram." /></div>
      {data.items.length ? <ul className="space-y-3">{data.items.map((n) => <li key={n.id} className={`panel p-4 ${n.read_at ? "" : "border-amber/50"}`}><div className="flex flex-wrap items-baseline justify-between gap-2"><h2 className="font-semibold">{n.title}</h2><time className="text-sm text-mute">{time(n.created_at)}</time></div><p className="mt-2 text-sm break-words whitespace-pre-line text-mute">{n.body}</p><div className="mt-3 flex flex-wrap items-center gap-2">{(n.opportunity_id || n.kind === "groupe") && <Link className="btn" href={n.opportunity_id ? `/analyse/?id=${n.opportunity_id}` : "/validation/"}>Voir l'opportunité</Link>}{n.deliveries.map((d) => <Tag key={d.channel} tone={d.status === "envoye" ? "gain" : d.status === "echec" ? "loss" : "amber"}>{d.channel === "telegram" ? "Telegram" : "E-mail"} : {d.status === "envoye" ? "envoyé" : d.status === "echec" ? `échec, ${d.error}` : "en attente"}</Tag>)}</div></li>)}</ul> : <Empty title="Aucune notification">Les alertes d'opportunités et de panne s'affichent ici, même sans Telegram ni e-mail.</Empty>}</>}</Load></Page>
  );
}

function Channel({ title, test, fields, reload, help }: { title: string; test: string; fields: FieldDef[]; reload: () => void; help: string }) {
  const ready = fields.every((f) => f.set || f.name === "smtp_port"), act = useAction(), [ok, setOk] = useState(false);
  return <Panel title={title} className="self-start" aside={<Tag tone={ready ? "gain" : "mute"}>{ready ? "Configuré" : "Non configuré"}</Tag>}><p className="text-sm text-mute">{help}</p>{ready && <button className="btn mt-3" disabled={act.busy} onClick={async () => { setOk(false); setOk(await act.run(() => api(`/notifications/test/${test}`, "POST"))); }}>{act.busy ? "Envoi…" : "Envoyer un test"}</button>}{act.error && <div className="mt-3"><Note tone="bad">{act.error}</Note></div>}{ok && <div className="mt-3"><Note tone="good">Message envoyé.</Note></div>}<details className="mt-4"><summary className="cursor-pointer text-sm font-medium">Configurer</summary><div className="mt-3"><SecretForm fields={fields} done={reload} /></div></details></Panel>;
}
