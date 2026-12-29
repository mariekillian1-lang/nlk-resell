"use client";
import { api } from "@/lib/api";
import type { FieldDef } from "@/lib/types";
import { Field, Form } from "./ui";

/** Les clés partent vers le serveur, chiffrées en base, et ne reviennent jamais dans le navigateur. */
export function SecretForm({ fields, done }: { fields: FieldDef[]; done: () => void }) {
  const any = fields.some((f) => f.set);
  return (
    <Form label="Enregistrer" onSubmit={async (f) => { await api("/secrets", "PUT", { values: Object.fromEntries([...f].filter(([, v]) => v)) }); done(); }}
      extra={any && <button type="button" className="btn btn-bad" onClick={() => confirm("Effacer ces identifiants ?") && api("/secrets", "PUT", { values: Object.fromEntries(fields.map((f) => [f.name, ""])) }).then(done)}>Effacer</button>}>
      {fields.map((f) => <Field key={f.name} label={f.label}><input className="field" name={f.name} type={/token|secret|password|key/.test(f.name) ? "password" : "text"} autoComplete="off" placeholder={f.set ? "Enregistré, laisser vide pour conserver" : ""} /></Field>)}
    </Form>
  );
}
