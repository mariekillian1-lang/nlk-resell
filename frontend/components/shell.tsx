"use client";
import { Activity, BadgeEuro, Bell, Boxes, CircleCheckBig, Gauge, Landmark, LogOut, type LucideIcon, Megaphone, Menu, Plug, Radar, ScanSearch, Scale, Settings, ShoppingBag, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { api, useData } from "@/lib/api";
import { ago } from "@/lib/format";
import { Field, Form, Note } from "./ui";

type Entry = [string, string, LucideIcon];
const NAV: [string, Entry[]][] = [
  ["Piloter", [["/", "Tableau de bord", Gauge], ["/finances/", "Finances", Landmark]]],
  ["Trouver", [["/radar/", "Radar", Radar], ["/cotes/", "Cotes", Scale], ["/opportunites/", "Opportunités", Sparkles], ["/analyse/", "Analyse", ScanSearch], ["/validation/", "Validation", CircleCheckBig]]],
  ["Gérer", [["/achats/", "Achats", ShoppingBag], ["/stock/", "Stock", Boxes], ["/annonces/", "Annonces", Megaphone], ["/ventes/", "Ventes", BadgeEuro]]],
  ["Système", [["/plateformes/", "Plateformes", Plug], ["/notifications/", "Notifications", Bell], ["/parametres/", "Paramètres", Settings], ["/administration/", "Administration", Activity]]],
];
const TABS = ["/", "/radar/", "/validation/", "/stock/"];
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
  const [open, setOpen] = useState(false);
  const n = useData<{ unread: number }>("/notifications/unread", 60000);
  const st = useData<{ worker: string; last_tick: string | null }>("/state", 60000);
  useEffect(() => { setOpen(false); n.reload(); }, [path]); // eslint-disable-line react-hooks/exhaustive-deps
  const w = st.error ? "inconnu" : st.data?.worker;
  const item = ([href, label, Icon]: Entry, compact = false) => {
    const on = here === href;
    return (
      <Link key={href} href={href} aria-current={on ? "page" : undefined}
        className={compact ? `flex flex-1 flex-col items-center gap-1 py-2 text-[11px] ${on ? "text-amber" : "text-mute"}`
          : `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${on ? "bg-raise font-medium text-text" : "text-mute hover:text-text"}`}>
        <Icon size={compact ? 21 : 18} className={on ? "text-amber" : ""} aria-hidden />{compact ? label.split(" ")[0] : label}
        {!compact && href === "/notifications/" && !!n.data?.unread && <span className="ml-auto rounded-full bg-amber px-1.5 text-xs font-semibold text-ink">{n.data.unread}</span>}
      </Link>
    );
  };
  const menu = (
    <>
      <nav aria-label="Principale" className="space-y-5">
        {NAV.map(([g, list]) => <div key={g}><p className="mb-1 px-3 text-xs text-mute/80">{g}</p>{list.map((e) => item(e))}</div>)}
      </nav>
      <div className="mt-6 space-y-3 border-t border-line pt-4 text-xs text-mute">
        <Link href="/administration/" className="flex items-center gap-2 px-3">
          <i className={`size-2 rounded-full ${w === "actif" ? "bg-gain" : w === "ralenti" ? "bg-amber" : "bg-loss"}`} />
          <span>Moteur {w === "arrete" ? "arrêté" : w ?? "…"}{st.data?.last_tick ? `, cycle ${ago(st.data.last_tick)}` : ""}</span>
        </Link>
        <button className="flex cursor-pointer items-center gap-2 px-3 py-1 hover:text-text" onClick={() => api("/auth/logout", "POST").finally(() => location.reload())}><LogOut size={14} />Se déconnecter</button>
      </div>
    </>
  );
  return (
    <div className="lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh overflow-y-auto border-r border-line px-3 py-5 lg:block"><Brand />{menu}</aside>
      <header className="sticky top-0 z-20 flex items-center justify-between border-b border-line bg-ink/95 px-4 pt-[env(safe-area-inset-top)] lg:hidden">
        <Brand small />
        <Link href="/notifications/" aria-label={`Notifications, ${n.data?.unread ?? 0} non lues`} className="relative p-3"><Bell size={20} />{!!n.data?.unread && <i className="absolute top-2.5 right-2.5 size-2 rounded-full bg-amber" />}</Link>
      </header>
      {open && <div className="fixed inset-0 z-30 overflow-y-auto bg-ink p-4 pb-24 lg:hidden"><div className="mb-4 flex items-center justify-between"><Brand small /><button aria-label="Fermer le menu" className="p-3" onClick={() => setOpen(false)}><X size={22} /></button></div>{menu}</div>}
      <main className="min-w-0 px-4 py-6 pb-28 sm:px-8 lg:py-8">{children}</main>
      <nav aria-label="Raccourcis" className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] lg:hidden">
        {NAV.flatMap(([, l]) => l).filter(([h]) => TABS.includes(h)).map((e) => item(e, true))}
        <button className="flex flex-1 flex-col items-center gap-1 py-2 text-[11px] text-mute" onClick={() => setOpen(true)}><Menu size={21} />Menu</button>
      </nav>
    </div>
  );
}

function Brand({ small }: { small?: boolean }) {
  return <Link href="/" className={`flex items-baseline gap-2 ${small ? "py-3" : "mb-6 px-3"}`}><span className="text-lg font-bold tracking-tight">NLK</span><span className="text-sm font-medium text-amber">Resell AI</span></Link>;
}

function Login({ done }: { done: () => Promise<unknown> }) {
  const { data, error } = useData<{ setup: boolean }>("/auth/state");
  const setup = data?.setup;
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div className="panel w-full max-w-sm p-6">
        <Brand small />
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
