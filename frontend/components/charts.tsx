"use client";
import { type PointerEvent, useState } from "react";
import { day, eur } from "@/lib/format";
import type { Est, Point } from "@/lib/types";

/** Courbe en paliers : le capital ne change qu'aux jours où une écriture existe, on n'interpole rien. */
export function Line({ points, label }: { points: Point[]; label: string }) {
  const [at, setAt] = useState<number | null>(null);
  if (!points.length) return <p className="grid h-44 place-items-center text-sm text-mute">Aucune donnée pour le moment</p>;
  const W = 600, H = 170, t = points.map((p) => +new Date(p.day)), end = Math.max(Date.now(), t[t.length - 1]);
  const lo = Math.min(0, ...points.map((p) => p.value)), hi = Math.max(1, ...points.map((p) => p.value)) * 1.1;
  const x = (ms: number) => (end === t[0] ? 0 : ((ms - t[0]) / (end - t[0])) * W), y = (v: number) => H - ((v - lo) / (hi - lo)) * H;
  let d = `M0,${y(points[0].value)}`;
  points.slice(1).forEach((p, i) => { d += `H${x(t[i + 1])}V${y(p.value)}`; });
  d += `H${W}`;
  const cur = points[at ?? points.length - 1];
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect(), ms = t[0] + ((e.clientX - r.left) / r.width) * (end - t[0]);
    setAt(Math.max(0, t.findLastIndex((v) => v <= ms)));
  };
  return (
    <figure>
      <figcaption className="mb-2 text-sm"><span className="text-xl font-semibold">{eur(cur.value)}</span> <span className="text-mute">{at == null ? "aujourd'hui" : `le ${day(cur.day)}`}</span></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="h-40 w-full touch-pan-y overflow-visible" role="img"
        aria-label={`${label} : ${points.map((p) => `${day(p.day)} ${eur(p.value)}`).join(", ")}`} onPointerMove={move} onPointerLeave={() => setAt(null)}>
        <line x1="0" x2={W} y1={y(0)} y2={y(0)} stroke="var(--color-line)" vectorEffect="non-scaling-stroke" />
        <path d={`${d}V${y(0)}H0Z`} fill="var(--color-amber)" opacity="0.1" />
        <path d={d} fill="none" stroke="var(--color-amber)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
        {at != null && <line x1={x(t[at])} x2={x(t[at])} y1="0" y2={H} stroke="var(--color-mute)" strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />}
      </svg>
      <div className="mt-1 flex justify-between text-xs text-mute"><span>{day(points[0].day)}</span><span>Aujourd'hui</span></div>
    </figure>
  );
}

export function Bars({ rows }: { rows: { label: string; value: number; sub: string }[] }) {
  if (!rows.length) return <p className="grid h-28 place-items-center text-sm text-mute">Aucune donnée pour le moment</p>;
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 0.01);
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.label} className="text-sm">
          <div className="flex justify-between gap-3"><span className="truncate">{r.label} <span className="text-mute">{r.sub}</span></span><span className="font-medium">{eur(r.value)}</span></div>
          <div className="mt-1 h-2 rounded-r bg-raise"><div className={`h-2 rounded-r ${r.value < 0 ? "bg-loss" : "bg-amber"}`} style={{ width: `${(Math.abs(r.value) / max) * 100}%` }} /></div>
        </li>
      ))}
    </ul>
  );
}

/** Où part l'argent de la vente : du prix payé par l'acheteur jusqu'à ce qui vous reste. */
export function Cascade({ est, detail }: { est: Est; detail?: boolean }) {
  const parts = [
    ["Achat et livraison", est.capital, "#8a6a4d"], ["Envoi et emballage", est.ship_out + est.packaging, "#5f666d"],
    ["Frais de plateforme", est.platform_fees, "#757d85"], ["Cotisations sociales", est.social, "#4d5359"],
  ] as const;
  const total = Math.max(est.revenue, parts.reduce((s, p) => s + p[1], 0));
  return (
    <div>
      <div className="flex h-3 gap-0.5 overflow-hidden rounded" role="img"
        aria-label={`Sur ${eur(est.revenue)} encaissés : ${parts.map((p) => `${p[0]} ${eur(p[1])}`).join(", ")}, bénéfice net ${eur(est.net)}`}>
        {parts.map(([n, v, c]) => <div key={n} title={`${n} : ${eur(v)}`} style={{ width: `${(v / total) * 100}%`, background: c }} />)}
        {est.net > 0 && <div title={`Bénéfice net : ${eur(est.net)}`} className="bg-gain" style={{ width: `${(est.net / total) * 100}%` }} />}
      </div>
      {detail && (
        <dl className="mt-3 space-y-1.5 text-sm">
          <div className="flex justify-between"><dt>Encaissé (vente et port facturé)</dt><dd className="font-medium">{eur(est.revenue)}</dd></div>
          {parts.map(([n, v, c]) => <div key={n} className="flex justify-between text-mute"><dt className="flex items-center gap-2"><i className="size-2.5 rounded-sm" style={{ background: c }} />{n}</dt><dd>−{eur(v)}</dd></div>)}
          <div className="flex justify-between border-t border-line pt-2 font-semibold"><dt className="flex items-center gap-2"><i className={`size-2.5 rounded-sm ${est.net > 0 ? "bg-gain" : "bg-loss"}`} />Bénéfice net estimé</dt><dd className={est.net > 0 ? "text-gain" : "text-loss"}>{eur(est.net)}</dd></div>
        </dl>
      )}
    </div>
  );
}
