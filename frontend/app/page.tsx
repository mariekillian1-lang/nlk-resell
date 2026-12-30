"use client";
import { Check, ChevronRight } from "lucide-react";
import Link from "next/link";
import { Confidence, Load, Page, Panel, Stat, Thumb } from "@/components/ui";
import { useData } from "@/lib/api";
import { eur } from "@/lib/format";
import type { Dash } from "@/lib/types";

export default function Home() {
  const { data: d, error } = useData<Dash>("/dashboard", 60000);
  const steps: [boolean, string, string, string][] = d ? [
    [d.setup.prices, "Vérifier un premier objet", "Entrez son prix et quelques ventes conclues, puis gardez-le.", "/analyse/"],
    [d.setup.watches, "Lancer une recherche automatique", "L'application surveille les annonces à votre place.", "/radar/"],
    [d.setup.alerts, "Recevoir les alertes sur votre téléphone", "Gratuit, avec Telegram.", "/notifications/"],
  ] : [], left = steps.filter(([ok]) => !ok).length;
  return (
    <Page title="Accueil">
      <Load error={error} ready={!!d}>{d && <>
        <section className="panel flex flex-wrap items-end justify-between gap-5 p-5 lg:p-6">
          <div><p className="text-sm text-mute">Vous pouvez dépenser</p><p className="mt-1 text-5xl font-semibold tracking-tight">{eur(Math.max(0, d.budget.available))}</p>
            <p className="mt-2 text-sm text-mute">{eur(d.budget.cash)} en caisse, moins {eur(d.budget.reserve)} de réserve{d.budget.committed > 0 && ` et ${eur(d.budget.committed)} d'achats validés`}.</p></div>
          <Link href="/analyse/" className="btn btn-main w-full px-6 sm:w-auto">Vérifier un objet</Link>
        </section>
        <Panel title={d.pending ? `À valider (${d.pending})` : "À valider"} aside={d.pending > 0 && <Link href="/validation/" className="text-sm underline">Tout voir</Link>}>
          {d.best.length ? <ol className="divide-y divide-line">{d.best.map((o) => (
            <li key={o.id}><Link href={`/analyse/?id=${o.id}`} className="flex items-center gap-4 py-3 hover:text-amber"><Thumb src={o.image} className="size-12" />
              <span className="min-w-0 flex-1"><span className="line-clamp-1 font-medium">{o.title}</span><span className="text-sm text-mute">{o.marketplace}, {eur(o.price)}</span></span>
              <span className="hidden sm:block"><Confidence level={o.confidence} /></span><span className="shrink-0 text-right"><span className="block font-semibold text-gain">+{eur(o.net)}</span><span className="text-xs text-mute">net estimé</span></span></Link></li>
          ))}</ol> : <p className="text-sm text-mute">Rien à décider pour l'instant. Les bonnes affaires s'affichent ici, et aucun achat ne part sans votre accord.</p>}
        </Panel>
        {left > 0 && <Panel title="Pour bien démarrer" aside={<span className="text-sm text-mute">{3 - left} sur 3</span>}><ol className="divide-y divide-line">{steps.map(([ok, t, sub, href]) => (
          <li key={href}><Link href={href} className="flex items-center gap-4 py-3 hover:text-amber"><span aria-hidden className={`grid size-7 shrink-0 place-items-center rounded-full border ${ok ? "border-gain text-gain" : "border-line text-mute"}`}>{ok && <Check size={15} />}</span>
            <span className="min-w-0 flex-1"><span className={`block font-medium ${ok ? "text-mute" : ""}`}>{t}{ok && <span className="sr-only"> (fait)</span>}</span><span className="text-sm text-mute">{sub}</span></span>{!ok && <ChevronRight size={18} className="shrink-0 text-mute" />}</Link></li>))}</ol></Panel>}
        <Panel title="Vos résultats" aside={<Link href="/finances/" className="text-sm underline">Détails</Link>}><dl className="grid grid-cols-2 gap-x-6 gap-y-5 lg:grid-cols-4">
          <Stat label="Bénéfice réalisé" value={eur(d.realised)} tone={d.realised < 0 ? "loss" : d.realised > 0 ? "gain" : undefined} sub="net, après tous les frais" />
          <Stat label="Bénéfice attendu" value={eur(d.expected)} sub="objets non vendus" />
          <Stat label="En stock" value={d.in_stock} sub={`${eur(d.locked)} immobilisés`} />
          <Stat label="Vendus" value={d.sold} sub={`sur ${d.bought} achetés`} /></dl></Panel>
      </>}</Load>
    </Page>
  );
}
