"use client";
import { ItemBoard } from "@/components/items";
import { Page } from "@/components/ui";
import { useData } from "@/lib/api";
import type { Item } from "@/lib/types";

export default function Stock() {
  const l = useData<Item[]>("/items");
  return <Page title="En stock" intro="Reçu, photographié, prêt puis mis en vente."><ItemBoard steps={["recu", "a_photographier", "pret", "en_vente"]} items={l.data} error={l.error} reload={l.reload} empty="Un achat passe en stock lorsque vous le marquez comme reçu." /></Page>;
}
