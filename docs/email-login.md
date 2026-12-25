# Signing in by email

Status: **settled** 2026-12-15, and **built** the same day (see How it is built, at the end). No real health information is entered before the board has approved, among other things, what is said under Open questions.

## Why

Everyone can in theory use ScoutID, but for guardians it is cumbersome. It leads to many support questions before a camp. It also allows only one email address per member, for recovering the password, so a second guardian has an even harder time.

If ScoutID one day lets guardians sign in with BankID, email sign-in may no longer be needed. That is expected to take a long time.

## Decided

1. Email is a second way to sign in, beside ScoutID.
2. The user enters **a number that identifies the member, and an email address**. The address alone is not enough, because siblings often share guardians and addresses. Guardians know their children's personal numbers.
3. If the address is registered in Scoutnet for that member, the app sends a short-lived link to it. See 9 for which addresses count.
4. The link signs in **as the member**. From there everything works as after signing in with ScoutID. The app does not tell a guardian from a scout, since its purpose is to collect information about the scout.
5. Who can use it (changed 2026-12-15). Every member can sign in by email to their own primary address. While the member is under 18, the guardian addresses work too (see 9). Leaders included: what keeps a parent's address from opening a troop is 12, not a ban on leaders. If a parent has put their own address as an adult member's primary address, the app cannot tell, and that is accepted.
6. Earlier drafts refused email sign-in for leaders, or for adults. 12 makes both unnecessary, and also covers other groups that appoint ledare under 18 (2026-12-15).
7. The page answers the same whether or not anything matched: "Om uppgifterna stämmer har vi skickat en länk." When nothing matches, the app instead sends a mail to the address that was entered, saying that this number and this address cannot be used to sign in (2026-12-15). So only the owner of the inbox learns it failed. The mail:
   - is the same for every failure (unknown number, address not registered, a guardian address of a member who is 18), so it never reveals whether someone is a member;
   - never repeats the number;
   - ends with what to check (the number, that the address is the one in Scoutnet) and whom to contact.

   The limit on mails per address covers these mails too, so the app cannot be used to flood an inbox.
8. The member is identified by **either a personal number or a member number, in the same field** ("Personnummer eller medlemsnummer"), 2026-12-15. The length tells them apart: a member number has at most 8 digits, a personal number 10 or 12. Personal numbers are accepted with or without century and dash.
9. A link can go to **either guardian address (only while the member is under 18) or the member's own primary address** in Scoutnet, but not to the alternative address (2026-12-15). The own address follows from 4: a scout with an address of their own signs in like a guardian. It adds no new risk, since ScoutID already sends password resets there. Whose the alternative address is, is unclear, and ScoutID does not use it.
10. The access log records how the member signed in: ScoutID, or email together with **which field the address came from** (guardian 1, guardian 2 or the member's own), never the address itself (2026-12-15). That answers "which guardian read this" without copying addresses into a log that is kept long. The field describes Scoutnet at the time of the access; if guardians are swapped later, old rows still name the old field.
11. Two people editing one answer (2026-12-15). The form shows when the answer was last changed and how: "via ScoutID", or "via e-post" with the address field. A save is refused if the answer changed after the form was opened; the app then shows the newer answer and keeps what the user wrote on screen so it is not lost. Otherwise one guardian could silently remove an allergy the other had just added.
12. **Reading or changing anyone else's information requires ScoutID** (2026-12-15). The session records how the member signed in, and the back-end checks it on every access to someone else's health or food information, beside the existing rules. Signed in by email, a member reaches only their own. A leader who signed in by email can fill in their own form, but sees their troop only after signing in with ScoutID. This holds for every role that gives access to others: troop leaders, the camp roles, and impersonation. The page tells such a leader why the troop is missing.
13. Turning 18 (2026-12-15). On the birthday the guardian addresses stop working; the member's own address keeps working. The answers stay, since they describe the member, who now owns them. No warning to the guardians beforehand and no notice to the member afterwards.

## What follows from this

- One new access rule (12) and no new pages after signing in.
- A guardian with several children signs in once for each child.
- The access log names the member as the actor. With email sign-in it also says which address field was used (see 10). When a parent uses the child's ScoutID, the log cannot tell, as today.
- Whether a scout may change what a guardian wrote (once an open question in the project brief) goes away: the app cannot tell them apart.

## Open questions

Those that affect the design most come first.

None. The board must still accept that access to an inbox, or to editing an address in Scoutnet, is access to that member's health information. That goes into the note for the board, written when the technical details are settled.

## Technical details

### Settled

1. **The link** (2026-12-15). It works once and for 15 minutes. The database keeps only a hash of its secret, with the member number, the address field (for 10) and the expiry, never the address; the row is deleted when used or expired. The link opens a page with a "Logga in" button, since some mail filters open links by themselves and would otherwise use it up. Every condition is checked again when the button is pressed: the member is still in the list, the address is still in that field, and a guardian field still belongs to someone under 18. The session then lasts 12 hours, as after ScoutID.
2. **Personal numbers** (2026-12-15). The app reads them from the member list and keeps them only in memory, never in the database. They travel in the request body, never in an address, since addresses end up in the logs of servers and proxies. They are never logged, not even in an error, and never put in a mail. Ten digits are matched against the twelve in the list, so nobody has to know the century.
3. **Limits** (2026-12-15). The neutral page means nobody learns anything by trying numbers, so the limits only stop flooding an inbox and using the app to send mail to random addresses. They count link mails and "no match" mails alike: per recipient address 3 an hour and 10 a day; per member 10 an hour (two guardians and the member); per sender IP 30 an hour, generous so that a meeting where every family fills in on the scout hall's wifi is not stopped. Over a limit the page answers as always and no mail is sent. The counters are kept in memory, addresses only as hashes, and a restart resets them.
4. **Sending mail** (2026-12-15). SMTP host, port and sender address come from the settings. In Trollbäcken that is the `postfix-mail` relay in the namespace, which passes mail on to Google Workspace, and the sender `noreply@trollbackensscoutkar.se`; the relay does not need the sender to be a real account. Since nobody reads replies, a contact address in the settings is named in every mail and on the sign-in page. Mail is sent after the page has answered, so the answer is as quick whether or not anything matched. The relay keeps no queue, so a mail can be lost when it restarts; the user asks again. The mails are plain text in Swedish with the group's name. Without a relay, development can use the mail catcher in `scripts`, which passes nothing on and shows the mails on a local page.
5. **A main switch** (2026-12-15). A setting turns email sign-in on or off. Off, the page offers only ScoutID and the email routes do not exist. Some groups, such as Mälarscouterna, have all members use ScoutID and will want it off. It is off by default, so a new installation chooses email sign-in on purpose; when it is on, the app refuses to start without the mail settings.

6. **Tests never mail real people** (2026-12-15). While `DEMO` is on, mail goes only to addresses on a list in the settings, and all other mail is dropped; the log says that a mail was dropped, never to whom. Tied to `DEMO` like impersonation, so a development or staging installation that reads the real member list cannot mail guardians even by mistake. Production, with `DEMO` off, has no such list.

## How it is built

The code is `core/server/email_login.py`, with the access rule in `core/server/auth.py`. Choices made while building it, beyond the above:

- **Rule 12 by removing roles.** Signed in by email, the member is handed to every module with no troop or group roles. Roles are what give access to others in every rule there is, so no module has to remember the check. The session also says how the member signed in (`signed_in_with`), for a future rule that does not go by roles. `/api/me` says `more_with_scoutid` when ScoutID would show more, and the page then tells the member so.
- **The secret is in the link's fragment** (`/email-link#…`). Browsers do not send the fragment, so the secret stays out of the logs of servers and proxies. The front-end shows the "Logga in" button and sends the secret in a request body.
- **The link remembers the page someone was on their way to** (`/email-link#…/packing`, 2026-12-25), since it may be opened in another browser than the one that asked. It can only lead to a page in the app.
- **The address is checked on every request, not only when the button is pressed.** The session keeps a keyed hash of the address, so an address removed from Scoutnet, or a guardian's address on the 18th birthday, ends the session within 15 minutes (the age of the member list) instead of 12 hours.
- **The link row holds a hash of the address keyed with the link's secret.** It is how the button press checks that the address is still in the field, and without the link it says nothing about the address.
- **One address and nothing else.** The address field refuses anything that is not a single address, such as two separated by a comma, and the relay is told to send to that address only. Otherwise one request could mail several inboxes, past the limit per address.
- **The link mail names the member**, so a guardian with several children knows which link is whose. The "no match" mail names nobody.
- **A guardian's address comes before the member's own** when both fields hold the same address, which is common for children, so the log says "guardian 1".
- **Impersonation can choose to be the member as signed in by email**, to see what is left without ScoutID.
- **The answer form** in Trollbäcken's food and health module sends the time of the answer it was opened with. A save over a newer answer gets 409, and the page shows the newer answer above what the user wrote.
- **The limit per sender IP needs the real address.** The container trusts `X-Forwarded-For` from anyone (`FORWARDED_ALLOW_IPS=*`), since the ingress's address is not known in advance. Someone who reaches the pod directly can choose their IP, but the limits per address still hold.
- **Development** uses a real mail relay, or the mail catcher in `core/testing/mail_catcher.py`, which `pnpm dev` starts on port 8125 and which shows what it got at <http://localhost:5173/fake-inbox>. Either way, `DEMO_MAIL_TO` decides who gets mail. The tests use the same catcher.
