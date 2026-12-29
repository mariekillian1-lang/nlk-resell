"use client";
import { OppCard } from "@/components/opps";
import { Empty, Load, Page } from "@/components/ui";
import { useData } from "@/lib/api";
import { eur } from "@/lib/format";
import type { Budget, Opp } from "@/lib/types";

export default function Validation() {
  const { data, error, reload } = useData<Opp[]>("/opportunities?status=en_attente");
  const b = useData<{ budget: Budget }>("/ledger");
  return (
    <Page title="Validation des achats" intro={<>Accepter réserve le budget et ouvre la page du vendeur. Aucun paiement n'est effectué par l'application.{b.data && <> Budget disponible : <b className="text-text">{eur(Math.max(0, b.data.budget.available))}</b>.</>}</>}>
      <Load error={error} ready={!!data}>{data?.length ? <div className="grid gap-4 xl:grid-cols-2">{data.map((o) => <OppCard key={o.id} o={o} actions onDone={() => { reload(); b.reload(); }} />)}</div> : <Empty title="Aucun achat à valider">Vous serez prévenu dès qu'une opportunité remplit vos critères.</Empty>}</Load>
    </Page>
  );
}
