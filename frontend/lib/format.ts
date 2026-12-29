const EUR = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
export const eur = (v: number | null | undefined) => (v == null ? "Inconnu" : EUR.format(v));
export const pct = (v: number | null | undefined) => (v == null ? "Inconnu" : `${v.toLocaleString("fr-FR")} %`);
export const day = (v: string | null) => (v ? new Date(v).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "Inconnue");
export const time = (v: string | null) => (v ? new Date(v).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "Jamais");
export const today = () => new Date().toLocaleDateString("sv-SE");

export function ago(v: string | null) {
  if (!v) return "jamais";
  const m = Math.max(0, Math.round((Date.now() - +new Date(v)) / 60000));
  return m < 1 ? "à l'instant" : m < 60 ? `il y a ${m} min` : m < 1440 ? `il y a ${Math.round(m / 60)} h` : `il y a ${Math.round(m / 1440)} j`;
}

/** Montant saisi à la française : « 12,50 » ou « 12.50 ». undefined = saisie invalide, null = vide. */
export function num(v: FormDataEntryValue | null): number | null | undefined {
  const s = String(v ?? "").replace(/[\s\u00a0\u202f€]/g, "").replace(",", ".");
  if (!s) return null;
  return /^\d+(\.\d{1,2})?$/.test(s) ? Number(s) : undefined;
}

export const CONF: Record<string, string> = { tres_fiable: "Très fiable", fiable: "Fiable", a_verifier: "À vérifier", insuffisant: "Données insuffisantes" };
export const OPP: Record<string, string> = { detectee: "Non retenue", en_attente: "En attente de validation", refusee: "Refusée", acceptee: "Achat validé", expiree: "Expirée" };
export const STEP: Record<string, string> = {
  achat_valide: "Achat validé", commande: "Commandé", en_livraison: "En livraison", recu: "Reçu", a_photographier: "À photographier",
  pret: "Prêt à vendre", en_vente: "En vente", vendu: "Vendu", expedie: "Expédié", termine: "Terminé", annule: "Annulé",
};
export const SRC: Record<string, string> = { ebay: "eBay", shopify: "Boutiques Shopify", rss: "Flux de bons plans", email: "Alertes e-mail", manuel: "Saisie manuelle" };
