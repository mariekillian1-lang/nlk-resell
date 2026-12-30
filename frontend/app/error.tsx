"use client";
import { Page } from "@/components/ui";

/** Une page en erreur ne vide jamais l'application : le menu reste utilisable. */
export default function PageError({ reset }: { reset: () => void }) {
  return (
    <Page title="Cette page n'a pas pu s'afficher" intro="Vos données ne sont pas touchées.">
      <div className="flex flex-wrap gap-2"><button className="btn btn-main" onClick={reset}>Réessayer</button><button className="btn" onClick={() => location.reload()}>Recharger l'application</button></div>
    </Page>
  );
}
