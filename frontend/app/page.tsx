"use client";
import Link from "next/link";
import { Bars, Line } from "@/components/charts";
import { Confidence, Load, Page, Panel, Score, Stat, Thumb } from "@/components/ui";
import { useData } from "@/lib/api";
import { eur } from "@/lib/format";
import type { Dash } from "@/lib/types";

export default function Dashboard() {
  const { data: d, error } = useData<Dash>("/dashboard", 60000);
  return (
    <Page title="Tableau de bord" intro="Tous les chiffres viennent de votre livre de caisse et de vos opérations enregistrées.">
      <Load error={error} ready={!!d}>{d && <>
        <section className="panel grid gap-6 p-5 lg:grid-cols-[1.1fr_2fr] lg:p-6">
          <div>
            <p className="text-sm text-mute">Capital disponible pour acheter</p>
            <p className="mt-1 text-5xl font-semibold tracking-tight">{eur(Math.max(0, d.budget.available))}</p>
            <p className="mt-2 text-sm text-mute">{eur(d.budget.cash)} en caisse, moins {eur(d.budget.reserve)} de réserve{d.budget.committed > 0 && ` et ${eur(d.budget.committed)} d'achats validés`}.</p>
            {d.pending > 0 ? <Link href="/validation/" className="btn btn-main mt-4">{d.pending} achat{d.pending > 1 ? "s" : ""} à valider</Link> : <Link href="/radar/" className="btn mt-4">Ouvrir le radar</Link>}
          </div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-3">
            <Stat label="Bénéfices réalisés" value={eur(d.realised)} tone={d.realised < 0 ? "loss" : d.realised > 0 ? "gain" : undefined} sub="nets, après tous les frais" />
            <Stat label="Bénéfices estimés" value={eur(d.expected)} sub="sur les objets non vendus" />
            <Stat label="Dépenses" value={eur(d.spent)} sub="achats, frais et charges" />
            <Stat label="Capital investi" value={eur(d.invested)} sub="depuis le début" />
            <Stat label="Capital immobilisé" value={eur(d.locked)} sub={`${d.in_stock} en stock`} />
            <Stat label="Chiffre d'affaires" value={eur(d.revenue)} sub="à ne pas confondre avec le bénéfice" />
            <Stat label="Produits achetés" value={d.bought} /><Stat label="Produits vendus" value={d.sold} />
            <Stat label="Opportunités détectées" value={d.detected} sub={`${d.pending} en attente`} />
          </dl>
        </section>
        <Panel title="Meilleures opportunités" aside={<Link href="/opportunites/" className="text-sm underline">Tout voir</Link>}>
          {d.best.length ? <ol className="divide-y divide-line">{d.best.map((o) => (
            <li key={o.id}><Link href={`/analyse/?id=${o.id}`} className="flex items-center gap-4 py-3 hover:text-amber"><Thumb src={o.image} className="size-12" />
              <span className="min-w-0 flex-1"><span className="line-clamp-1 font-medium">{o.title}</span><span className="text-sm text-mute">{o.marketplace}, {eur(o.price)}</span></span>
              <span className="hidden sm:block"><Confidence level={o.confidence} /></span><span className="font-semibold text-gain">{eur(o.net)}</span><Score value={o.score} /></Link></li>
          ))}</ol> : <p className="text-sm text-mute">Aucune opportunité ne remplit vos critères. Le moteur a besoin de <Link className="text-text underline" href="/cotes/">cotes</Link> (la valeur de revente des produits visés) et de <Link className="text-text underline" href="/radar/">surveillances</Link>.</p>}
        </Panel>
        <div className="grid gap-6 lg:grid-cols-2">
          <Panel title="Évolution du capital"><Line points={d.capital} label="Trésorerie" /></Panel>
          <Panel title="Bénéfices cumulés"><Line points={d.profits} label="Bénéfices cumulés" /></Panel>
          <Panel title="Achats par catégorie"><Bars rows={d.by_category.map((r) => ({ label: r.label, value: r.value, sub: `${r.n} objet${r.n > 1 ? "s" : ""}` }))} /></Panel>
          <Panel title="Bénéfice par source d'achat"><Bars rows={d.by_source.map((r) => ({ label: r.label, value: r.value, sub: `${r.n} vente${r.n > 1 ? "s" : ""}` }))} /></Panel>
        </div>
        <Panel title="Rentabilité moyenne par produit vendu"><dl className="grid gap-5 sm:grid-cols-3"><Stat label="Bénéfice net réel" value={d.gap.avg_net == null ? "Pas encore de vente" : eur(d.gap.avg_net)} /><Stat label="Bénéfice estimé à l'achat" value={d.gap.avg_est == null ? "Pas encore de vente" : eur(d.gap.avg_est)} /><Stat label="Écart moyen" value={d.gap.avg_gap == null ? "Pas encore de vente" : eur(d.gap.avg_gap)} sub="réel moins estimé" /></dl></Panel>
      </>}</Load>
    </Page>
  );
}
