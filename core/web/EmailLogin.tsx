import { useMutation } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { ApiError, api, read } from "./backend/client";
import { useThisPage } from "./session";
import { Button, Notice } from "./ui/components";

/** Ask for a sign-in link. The answer is the same whether or not the number and address matched. */
export function EmailLogin({ contact }: { contact: string | null }) {
  const to = useThisPage();
  const send = useMutation({
    mutationFn: (body: { number: string; email: string }) =>
      read(api.POST("/api/email-login", { body: { ...body, to } })),
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    send.mutate({ number: String(form.get("number")), email: String(form.get("email")) });
  };
  if (send.isSuccess)
    return (
      <div role="status" className="sign-in-email card stack">
        <h2 className="card-title">Titta i din e-post</h2>
        <p>Om uppgifterna stämmer har vi skickat en länk till e-postadressen. Länken gäller i 15 minuter.</p>
        <p className="hint">
          Hittar du inget mejl? Titta i skräpposten.{contact && ` Frågor? Kontakta ${contact}.`}
        </p>
        <div className="actions">
          <Button variant="secondary" label="Skicka en ny länk" onPress={() => send.reset()} />
        </div>
      </div>
    );
  return (
    <form onSubmit={submit} className="sign-in-email card stack">
      <div>
        <h2 className="card-title">Logga in med e-post</h2>
        <p className="hint">För vårdnadshavare, och för medlemmar som inte använder ScoutID.</p>
      </div>
      <div>
        <label htmlFor="number">Medlemmens personnummer eller medlemsnummer</label>
        <input id="number" name="number" required maxLength={20} autoComplete="off" />
      </div>
      <div>
        <label htmlFor="email">E-postadress</label>
        <span className="hint" id="email-hint">
          Den som står i Scoutnet: medlemmens egen, eller en vårdnadshavares om medlemmen är under 18 år.
        </span>
        <input
          id="email"
          name="email"
          type="email"
          required
          maxLength={254}
          autoComplete="email"
          aria-describedby="email-hint"
        />
      </div>
      <div className="actions">
        <Button submit label="Skicka länk" variant="secondary" disabled={send.isPending} />
      </div>
      {send.isError && (
        <Notice tone="danger" alert>
          Det gick inte att skicka. Försök igen om en stund.
        </Notice>
      )}
    </form>
  );
}

/** Where a sign-in link leads. A button, since some mail filters open links and would use them up. */
export function EmailLink() {
  // The secret is in the fragment, which the browser never sends to a server.
  // After it comes the page to open, if someone was on their way to one.
  const [, secret = "", to = "/"] = window.location.hash.match(/^#([^/]*)(\/.*)?$/) ?? [];
  // With the origin, since a browser reads `//example.org` as another site.
  const wanted = window.location.origin + to;
  const use = useMutation({
    mutationFn: () => read(api.POST("/api/email-login/redeem", { body: { secret } })),
    onSuccess: () => window.location.assign(wanted),
  });
  if (use.isError) {
    const used = use.error instanceof ApiError && use.error.status === 400;
    return (
      <>
        <div className="sign-in-text">
          <h1 className="sign-in-title">Logga in</h1>
        </div>
        <div className="sign-in-action stack">
          <Notice tone="danger" alert>
            {used
              ? "Länken fungerar inte. Den gäller i 15 minuter och kan bara användas en gång."
              : "Något gick fel. Försök igen om en stund."}
          </Notice>
          <Button href={wanted} label="Be om en ny länk" />
        </div>
      </>
    );
  }
  return (
    <>
      <div className="sign-in-text">
        <h1 className="sign-in-title">Logga in</h1>
        <p className="sign-in-pitch">Tryck på knappen för att logga in.</p>
      </div>
      <div className="sign-in-action">
        <Button label="Logga in" disabled={!secret || use.isPending} onPress={() => use.mutate()} />
      </div>
    </>
  );
}
