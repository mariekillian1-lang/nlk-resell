"use client";
import { ChevronRight, ExternalLink } from "lucide-react";
import Link from "next/link";
import { eur } from "@/lib/format";
import type { Product } from "@/lib/types";

const Out = ({ href, main, children }: { href: string; main?: boolean; children: string }) => <a href={href} target="_blank" rel="noreferrer" className={`btn ${main ? "btn-main" : ""}`}>{children} <ExternalLink size={14} /></a>;

export const proof = (p: Product) => (p.proof ? `${p.proof.millions.toLocaleString("fr-FR", { maximumFractionDigits: 0 })} millions vendus` : "Ajouté par vous");
export const ready = (p: Product) => (p.max_total ?? 0) >= 1;

/** Où chercher l'objet, prix maximum déjà rempli. L'utilisateur ouvre et lit ces pages lui-même. */
export function Search({ p }: { p: Product }) {
  return <div className="flex flex-wrap gap-2"><Out href={p.links.leboncoin} main>Chercher sur Leboncoin</Out><Out href={p.links.ebay}>Chercher sur eBay</Out></div>;
}

export function SoldLink({ p }: { p: Product }) { return <Out href={p.links.sold} main>Voir à combien il se vend</Out>; }

export function ProductRow({ p }: { p: Product }) {
  return (
    <li><Link href={`/analyse/?p=${p.key}`} className="flex items-center gap-3 py-3.5 hover:text-amber">
      <span className="min-w-0 flex-1"><span className="block font-medium">{p.label}</span><span className="text-sm text-mute">{proof(p)}</span></span>
      <span className="shrink-0 text-right text-sm">{ready(p) ? <><span className="block font-semibold text-gain">{eur(p.max_total)} max</span><span className="text-mute">à l'achat</span></>
        : p.max_total != null ? <span className="text-loss">Pas rentable</span> : p.mixed ? <span className="text-amber">Prix à revoir</span> : p.sold.length ? <span className="text-mute">1 prix sur 2</span> : null}</span>
      <ChevronRight size={18} className="shrink-0 text-mute" /></Link></li>
  );
}
