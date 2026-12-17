"""A mail relay that passes nothing on, for those without a real one. The tests use it too.

It speaks enough SMTP for Python's smtplib and keeps every mail in memory. `pnpm dev` starts it on port 8125
and shows what it got at http://localhost:5173/fake-inbox. Point SMTP_HOST and SMTP_PORT at it to use it.
"""

import asyncio
import html
import os
import re
from contextlib import asynccontextmanager
from email import message_from_bytes, policy
from email.message import EmailMessage

from fastapi import FastAPI
from fastapi.responses import HTMLResponse


class FakeSmtp:
    def __init__(self):
        self.inbox: list[EmailMessage] = []

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> asyncio.Server:
        """Port 0 picks a free one: see `server.sockets[0].getsockname()`."""
        return await asyncio.start_server(self._talk, host, port)

    async def _talk(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        def say(line: str) -> None:
            writer.write(f"{line}\r\n".encode())

        say("220 fake-smtp ESMTP")
        try:
            while line := await reader.readline():
                verb = line[:4].decode(errors="replace").upper()
                if verb == "DATA":
                    say("354 End with <CR><LF>.<CR><LF>")
                    await writer.drain()
                    lines = []
                    while (data := await reader.readline()) not in (b".\r\n", b".\n", b""):
                        lines.append(data[1:] if data.startswith(b"..") else data)
                    self.inbox.append(message_from_bytes(b"".join(lines), policy=policy.default))
                    say("250 Kept")
                elif verb == "QUIT":
                    say("221 Bye")
                    break
                elif verb in ("HELO", "EHLO", "MAIL", "RCPT", "RSET", "NOOP"):
                    say("250 OK")
                else:
                    say("502 Not implemented")
                await writer.drain()
        finally:
            writer.close()


catcher = FakeSmtp()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with await catcher.start(port=int(os.environ.get("MAIL_CATCHER_PORT", "8125"))):
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/fake-inbox", response_class=HTMLResponse)
def inbox() -> str:
    """Every mail the app has sent since the catcher started, newest first."""

    def link(match: re.Match) -> str:
        return f'<a href="{match[0]}">{match[0]}</a>'

    mails = "".join(
        f"<article><p><strong>Till {html.escape(mail['To'])}</strong>: {html.escape(mail['Subject'])}</p>"
        f"<pre>{re.sub(r'https?://[^\s<]+', link, html.escape(mail.get_content()))}</pre></article>"
        for mail in reversed(catcher.inbox)
    )
    return f"""<!doctype html><html lang="sv"><meta charset="utf-8"><title>Inkorg</title>
        <body style="font-family: sans-serif; max-width: 50rem; margin: 2rem auto; padding: 0 1rem">
        <h1>Inkorg</h1><p>Allt appen har mejlat hit sedan den här sidan startade. Inget har skickats vidare.
        Ladda om för nya.</p>
        {mails or "<p>Inga mejl än.</p>"}"""
