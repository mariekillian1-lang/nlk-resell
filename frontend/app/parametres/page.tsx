"use client";
import { useState } from "react";
import { SecretForm } from "@/components/secrets";
import { Field, Form, Load, Note, Page, Panel } from "@/components/ui";
import { api, ApiError, useData } from "@/lib/api";
import { CONF, num } from "@/lib/format";
import type { Category, FieldDef } from "@/lib/types";

const G: [string, [string, string, string?][]][] = [
  ["Capital et objectifs", [["safety_reserve", "Réserve de sécurité (€)", "Jamais proposée à l'achat"], ["min_profit", "Bénéfice net minimum (€)", "En dessous, aucune alerte"], ["target_profit_min", "Objectif bas (€)"], ["target_profit_max", "Objectif haut (€)"], ["min_score", "Score minimum"], ["max_alerts_per_hour", "Alertes maximum par heure"]]],
  ["Hypothèses de calcul", [["social_rate_pct", "Cotisations sociales (%)", "Micro-entreprise, vente de marchandises : 12,3 % et formation, sur le chiffre d'affaires"], ["fee_vat_pct", "TVA sur les frais eBay (%)", "Non récupérable en franchise de TVA"], ["ship_out_cost", "Votre coût d'envoi (€)"], ["ship_out_charged", "Port facturé à l'acheteur (€)"], ["packaging_cost", "Emballage (€)"], ["unknown_ship_in", "Port d'achat si inconnu (€)"]]],
];

export default function Parametres() {
  const { data, error, reload } = useData<{ settings: Record<string, number | string | boolean>; categories: Category[] }>("/settings");
  const n = useData<{ channels: Record<string, FieldDef[]> }>("/notifications"), [ok, setOk] = useState(false), s = data?.settings;
  const check = (k: string, l: string) => <label className="flex items-center gap-2 text-sm"><input type="checkbox" name={k} defaultChecked={!!s?.[k]} className="size-4 accent-amber" />{l}</label>;
  return (
    <Page title="Paramètres" intro="Chaque modification recalcule les opportunités ouvertes."><Load error={error} ready={!!data}>{s && data && <>
      <Form label="Enregistrer les paramètres" onSubmit={async (f) => { setOk(false); const b: Record<string, unknown> = { min_confidence: f.get("min_confidence") }; for (const [, l] of G) for (const [k, lab] of l) { const v = num(f.get(k)); if (v == null) throw new ApiError(`Valeur invalide : ${lab}`, 0); b[k] = v; } for (const k of ["notify_telegram", "notify_email", "vinted_pro"]) b[k] = f.get(k) === "on"; await api("/settings", "PUT", b); setOk(true); reload(); }}>
        {G.map(([t, l]) => <Panel key={t} title={t}><div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{l.map(([k, lab, hint]) => <Field key={k} label={lab} hint={hint}><input className="field" name={k} inputMode="decimal" defaultValue={String(s[k]).replace(".", ",")} required /></Field>)}{t === "Capital et objectifs" && <Field label="Confiance minimum"><select className="field" name="min_confidence" defaultValue={String(s.min_confidence)}>{["a_verifier", "fiable", "tres_fiable"].map((c) => <option key={c} value={c}>{CONF[c]}</option>)}</select></Field>}</div></Panel>)}
        <Panel title="Options"><div className="space-y-3">{check("notify_telegram", "Alertes Telegram")}{check("notify_email", "Alertes par e-mail")}{check("vinted_pro", "J'ai un compte Vinted Pro (autorise les annonces Vinted)")}</div></Panel>{ok && <Note tone="good">Paramètres enregistrés.</Note>}</Form>
      <Panel title="Catégories"><p className="mb-3 text-sm text-mute">Désactivez celles que vous ne voulez pas. La commission est celle d'eBay.fr pour les professionnels, hors TVA.</p><ul className="grid gap-x-8 sm:grid-cols-2">{data.categories.map((c) => <li key={c.slug} className="border-b border-line py-2 text-sm"><label className="flex items-center gap-3"><input type="checkbox" checked={c.enabled} className="size-4 accent-amber" onChange={() => api("/categories", "PUT", { ...c, enabled: !c.enabled }).then(reload)} /><span className="flex-1">{c.label}</span><span className="text-mute">{c.ebay_fee_pct.toLocaleString("fr-FR")} %</span></label></li>)}</ul>
        <details className="mt-4"><summary className="cursor-pointer text-sm font-medium">Ajouter une catégorie</summary><div className="mt-3"><Form label="Ajouter" onSubmit={async (f) => { const label = String(f.get("label")).trim(), fee = num(f.get("fee")); if (fee == null) throw new ApiError("Commission invalide", 0); await api("/categories", "PUT", { slug: label.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""), label, ebay_fee_pct: fee, counterfeit_risk: f.get("risk") === "on" }); reload(); }}><div className="grid gap-4 sm:grid-cols-2"><Field label="Nom"><input className="field" name="label" required minLength={2} /></Field><Field label="Commission eBay (%)"><input className="field" name="fee" inputMode="decimal" defaultValue="9" required /></Field></div><label className="flex items-center gap-2 text-sm"><input type="checkbox" name="risk" className="size-4 accent-amber" />Exposée à la contrefaçon</label></Form></div></details></Panel>
      {n.data && <Panel title="Rédaction d'annonces par Claude (facultatif et payant)"><p className="mb-3 text-sm text-mute">Sans clé, les annonces utilisent un modèle de texte gratuit. Avec une clé, Claude Haiku 5.5 rédige pour 0,10 $ par million de jetons lus et 0,50 $ par million de jetons écrits, soit bien moins d'un centime par annonce. Facturé par Anthropic, hors de votre capital d'achat.</p><SecretForm fields={n.data.channels.claude} done={n.reload} /></Panel>}</>}</Load></Page>
  );
}
