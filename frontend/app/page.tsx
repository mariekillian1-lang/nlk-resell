"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { ProductRow, ready } from "@/components/products";
import { Load, Page, Panel, Thumb } from "@/components/ui";
import { useData } from "@/lib/api";
import { eur } from "@/lib/format";
import type { Dash, Item, Product } from "@/lib/types";

const TODO: Record<string, [string, string]> = {
  achat_valide: ["Payez cet achat chez le vendeur", "/achats/"], commande: ["Attendez la livraison, puis marquez-le reçu", "/achats/"], en_livraison: ["Marquez-le reçu à son arrivée", "/achats/"],
  recu: ["Mettez-le en vente", "/annonces/"], a_photographier: ["Prenez les photos", "/stock/"], pret: ["Mettez-le en vente", "/annonces/"], vendu: ["Expédiez-le", "/ventes/"],
};

/** L'accueil ne montre qu'une chose : la prochaine action utile. */
export default function Home() {
  const d = useData<Dash>("/dashboard", 60000), p = useData<Product[]>("/products"), it = useData<Item[]>("/items");
  const go = p.data?.filter(ready) ?? [], todo = it.data?.filter((i) => TODO[i.status]) ?? [];
  const Next = ({ title, text, children }: { title: string; text: string; children: ReactNode }) => (
    <section className="panel border-amber/60 p-5 lg:p-6"><p className="text-sm font-medium text-amber">À faire maintenant</p><h2 className="mt-1 text-2xl font-semibold tracking-tight text-balance">{title}</h2><p className="mt-1 mb-4 max-w-2xl text-sm text-mute">{text}</p>{children}</section>
  );
  return (
    <Page title="Accueil" intro={d.data && <>Vous pouvez dépenser <b className="text-text">{eur(Math.max(0, d.data.budget.available))}</b>{d.data.sold > 0 && <>. Bénéfice réalisé : <b className="text-text">{eur(d.data.realised)}</b></>}.</>}>
      <Load error={d.error ?? p.error ?? it.error} ready={!!d.data && !!p.data && !!it.data}>{d.data && <>
        {d.data.pending > 0 ? <Next title={d.data.pending > 1 ? `Décidez pour ${d.data.pending} achats` : "Décidez pour un achat"} text="Ces annonces sont rentables d'après vos prix. Acceptez ou refusez : rien n'est payé sans vous.">
            <ul className="mb-4 divide-y divide-line">{d.data.best.slice(0, 3).map((o) => <li key={o.id}><Link href={`/analyse/?id=${o.id}`} className="flex items-center gap-4 py-3 hover:text-amber"><Thumb src={o.image} className="size-12" /><span className="min-w-0 flex-1"><span className="line-clamp-1 font-medium">{o.title}</span><span className="text-sm text-mute">{o.marketplace}, {eur(o.price)}</span></span><span className="shrink-0 font-semibold text-gain">+{eur(o.net)}</span></Link></li>)}</ul>
            <Link href="/validation/" className="btn btn-main">Voir et décider</Link></Next>
          : todo.length ? <Next title={TODO[todo[0].status][0]} text={todo[0].title}><Link href={TODO[todo[0].status][1]} className="btn btn-main">Continuer</Link></Next>
          : <Next title="Regardez quoi acheter et où le revendre" text="L'application cherche des occasions en stock et calcule ce qu'il vous reste. Vous n'avez plus qu'à vérifier, puis acheter."><Link href="/affaires/" className="btn btn-main">Voir les affaires du jour</Link></Next>}
        {go.length > 0 && <Panel title="Vos produits prêts" aside={<Link href="/analyse/" className="text-sm underline">En ajouter</Link>}><ul className="-my-2 divide-y divide-line">{go.map((x) => <ProductRow key={x.key} p={x} />)}</ul></Panel>}
        <Panel title="Comment ça marche"><ol className="grid gap-4 text-sm sm:grid-cols-4">{[["Regarder", "les affaires trouvées dans les boutiques."], ["Vérifier", "à combien l'objet se vend vraiment."], ["Acheter", "sur le site de la boutique."], ["Revendre", "et suivre votre bénéfice."]].map(([a, b], i) => <li key={a}><span className="font-semibold">{i + 1}. {a}</span> <span className="text-mute">{b}</span></li>)}</ol></Panel>
      </>}</Load>
    </Page>
  );
}
