"use client";
import { ItemBoard } from "@/components/items";
import { Page } from "@/components/ui";
import { useData } from "@/lib/api";
import type { Item } from "@/lib/types";

export default function Ventes() {
  const l = useData<Item[]>("/items");
  return <Page title="Ventes" intro="Le bénéfice réel de chaque vente, après tous les frais."><ItemBoard steps={["vendu", "expedie", "termine"]} items={l.data} error={l.error} reload={l.reload} empty="Une vente apparaît ici lorsque vous marquez un objet en vente comme vendu." /></Page>;
}
