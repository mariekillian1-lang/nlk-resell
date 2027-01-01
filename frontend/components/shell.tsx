"use client";
import { Bell, Boxes, Flame, House, LogOut, type LucideIcon, Radar, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { api, useData } from "@/lib/api";
import { ago } from "@/lib/format";
import { Field, Form, Note } from "./ui";

/** Cinq rubriques. Une rubrique ouvre sa première page ; les autres deviennent ses onglets. */
type Section = { label: string; icon: LucideIcon; pages: [string, string][] };
const NAV: Section[] = [
  { label: "Accueil", icon: House, pages: [["/", "Accueil"]] },
  { label: "Affaires", icon: Flame, pages: [["/affaires/", "Acheter et revendre"], ["/analyse/", "Calculer un prix"]] },
  { label: "Annonces", icon: Radar, pages: [["/radar/", "Annonces trouvées"], ["/validation/", "À valider"], ["/opportunites/", "Historique"]] },
  { label: "Mes objets", icon: Boxes, pages: [["/stock/", "En stock"], ["/achats/", "Achats"], ["/annonces/", "Mettre en vente"], ["/ventes/", "Ventes"], ["/finances/", "Argent"]] },
  { label: "Réglages", icon: Settings, pages: [["/notifications/", "Alertes"], ["/plateformes/", "Sources"], ["/cotes/", "Objets suivis"], ["/parametres/", "Calculs"], ["/administration/", "État du système"]] },
];
const Me = createContext({ email: "", role: "" });
export const useMe = () => useContext(Me);

export function Shell({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<{ email: string; role: string } | null | undefined>(undefined);
  const load = () => api<{ email: string; role: string }>("/auth/me").then(setMe, () => setMe(null));
  useEffect(() => {
    load();
    const out = () => setMe(null);
    window.addEventListener("nlk-logout", out);
    return () => window.removeEventListener("nlk-logout", out);
  }, []);
  if (me === undefined) return <div className="grid min-h-dvh place-items-center text-mute" role="status">Chargement…</div>;
  if (!me) return <Login done={load} />;
  return <Me.Provider value={me}><Frame>{children}</Frame></Me.Provider>;
}

function Frame({ children }: { children: ReactNode }) {
  const path = usePathname(), here = path.endsWith("/") ? path : path + "/";
  const n = useData<{ unread: number }>("/notifications/unread", 60000);
  const st = useData<{ worker: string; last_tick: string | null }>("/state", 60000);
  useEffect(() => { n.reload(); }, [path]); // eslint-disable-line react-hooks/exhaustive-deps
  const w = st.error ? "inconnu" : st.data?.worker, unread = n.data?.unread ?? 0;
  const section = NAV.find((s) => s.pages.some(([h]) => h === here)) ?? NAV[0];
  const links = (compact: boolean) => NAV.map(({ label, icon: Icon, pages }) => {
    const on = label === section.label;
    return (
      <Link key={label} href={pages[0][0]} aria-current={on ? "page" : undefined}
        className={compact ? `flex min-w-0 flex-1 flex-col items-center gap-1 py-2 text-[11px] ${on ? "text-amber" : "text-mute"}`
          : `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${on ? "bg-raise font-medium text-text" : "text-mute hover:text-text"}`}>
        <Icon size={compact ? 21 : 18} className={on ? "text-amber" : ""} aria-hidden />{label}
      </Link>
    );
  });
  const bell = <Link href="/notifications/" aria-label={`Alertes, ${unread} non lues`} className="relative p-3 text-mute hover:text-text"><Bell size={20} />{!!unread && <i className="absolute top-2.5 right-2.5 size-2 rounded-full bg-amber" />}</Link>;
  const status = (
    <Link href="/administration/" className="flex items-center gap-2 text-xs text-mute">
      <i className={`size-2 shrink-0 rounded-full ${w === "actif" ? "bg-gain" : w === "ralenti" ? "bg-amber" : "bg-loss"}`} />
      <span>{w === "actif" ? "Recherche active" : w === "arrete" ? "Recherche arrêtée" : w === "ralenti" ? "Recherche ralentie" : w ? "État inconnu" : "…"}{st.data?.last_tick ? `, ${ago(st.data.last_tick)}` : ""}</span>
    </Link>
  );
  const out = <button className="flex cursor-pointer items-center gap-2 text-xs text-mute hover:text-text" onClick={() => api("/auth/logout", "POST").finally(() => location.reload())}><LogOut size={14} />Se déconnecter</button>;
  return (
    <div className="lg:grid lg:grid-cols-[13rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-line px-3 py-5 lg:flex">
        <div className="mb-5 flex items-center justify-between pl-3"><Brand />{bell}</div>
        <nav aria-label="Principale" className="space-y-1">{links(false)}</nav>
        <div className="mt-auto space-y-3 px-3">{status}{out}</div>
      </aside>
      <header className="sticky top-0 z-20 flex items-center justify-between border-b border-line bg-ink/95 px-4 pt-[env(safe-area-inset-top)] lg:hidden"><Brand />{bell}</header>
      <main className="min-w-0 px-4 py-5 pb-28 sm:px-8 lg:py-8">
        {section.pages.length > 1 && (
          <nav aria-label={section.label} className="mx-auto mb-6 flex max-w-6xl flex-wrap gap-2">
            {section.pages.map(([h, l]) => <Link key={h} href={h} aria-current={h === here ? "page" : undefined} className={`rounded-full border px-3.5 py-2 text-sm ${h === here ? "border-amber font-medium text-text" : "border-line text-mute hover:text-text"}`}>{l}</Link>)}
          </nav>
        )}
        {children}
        {section.label === "Réglages" && <div className="mx-auto mt-8 flex max-w-6xl items-center justify-between gap-4 lg:hidden">{status}{out}</div>}
      </main>
      <nav aria-label="Rubriques" className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] lg:hidden">{links(true)}</nav>
    </div>
  );
}

function Brand() {
  return <Link href="/" className="flex items-baseline gap-2 py-3"><span className="text-lg font-bold tracking-tight">NLK</span><span className="text-sm font-medium text-amber">Resell AI</span></Link>;
}

function Login({ done }: { done: () => Promise<unknown> }) {
  const { data, error } = useData<{ setup: boolean }>("/auth/state");
  const setup = data?.setup;
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div className="panel w-full max-w-sm p-6">
        <Brand />
        <h1 className="mt-2 mb-5 text-xl font-semibold">{setup ? "Créer votre compte administrateur" : "Connexion"}</h1>
        {error && <div className="mb-4"><Note tone="bad">{error}</Note></div>}
        {data && (
          <Form label={setup ? "Créer le compte" : "Se connecter"} onSubmit={async (f) => {
            await api(setup ? "/auth/setup" : "/auth/login", "POST", Object.fromEntries(f)); await done();
          }}>
            <Field label="E-mail"><input className="field" name="email" type="email" autoComplete="username" required /></Field>
            <Field label="Mot de passe" hint={setup ? "12 caractères minimum" : undefined}><input className="field" name="password" type="password" minLength={setup ? 12 : 1} autoComplete={setup ? "new-password" : "current-password"} required /></Field>
            {setup && <Field label="Jeton d'installation" hint="Valeur de SETUP_TOKEN, dans backend/.env ou chez votre hébergeur"><input className="field" name="token" autoComplete="off" required /></Field>}
          </Form>
        )}
      </div>
    </main>
  );
}
