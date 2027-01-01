"""Settings, read from the environment. `.env.example` describes each one."""

import re
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # An error would otherwise show what was set, keys included, in the log.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    PUBLIC_URL: str
    GROUP_NAME: str
    # NoDecode lets these be written as "a,b" instead of JSON. No default, so each installation names its own.
    MODULES: Annotated[list[str], NoDecode]
    # On until someone turns it off, so an installation has to opt in to real data.
    DEMO: bool = True
    # Records who read or changed what about whom. On unless someone turns it off.
    ACCESS_LOG: bool = True
    ALLOW_IMPERSONATION: bool = False
    IMPERSONATOR_ROLES: Annotated[list[str], NoDecode] = []

    DATABASE_URL: str
    # The PostgreSQL schema the app's tables are in, so that several apps can share one database.
    DATABASE_SCHEMA: str = "public"
    SESSION_SECRET: str
    ENCRYPTION_KEYS: Annotated[list[str], NoDecode]

    SCOUTID_ISSUER: str
    SCOUTID_CLIENT_ID: str
    SCOUTID_CLIENT_SECRET: str

    SCOUTNET_URL: str = "https://www.scoutnet.se"
    # Where the people come from: a scout group's member list, or an event's project. One of them, never both.
    SCOUTNET_GROUP_ID: str = ""
    SCOUTNET_MEMBERLIST_KEY: str = ""
    SCOUTNET_PROJECT_ID: str = ""
    SCOUTNET_PARTICIPANTS_KEY: str = ""
    SCOUTNET_QUESTIONS_KEY: str = ""
    # Lets those on the group's waiting list sign in too. Off until someone turns it on.
    SCOUTNET_WAITING_LIST: bool = False
    # Keeps the member list in this file and reads it from there instead of from Scoutnet. Only for development.
    SCOUTNET_CACHE_FILE: Path | None = None

    # Off until someone turns it on, so a group chooses email sign-in on purpose.
    EMAIL_LOGIN: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 25
    MAIL_FROM: str = ""
    # Named in every mail and on the sign-in page, since nobody reads replies to MAIL_FROM.
    CONTACT_EMAIL: str = ""
    # While DEMO is on, mail goes only to these. "@example.org" lets through a whole domain.
    DEMO_MAIL_TO: Annotated[list[str], NoDecode] = []

    @field_validator("MODULES", "ENCRYPTION_KEYS", "IMPERSONATOR_ROLES", "DEMO_MAIL_TO", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        return [part.strip() for part in value.split(",") if part.strip()] if isinstance(value, str) else value

    @field_validator("PUBLIC_URL")
    @classmethod
    def _https_unless_local(cls, value: str) -> str:
        url = urlsplit(value)
        if url.scheme != "https" and url.hostname != "localhost":
            raise ValueError("must be https, because the session cookie would otherwise travel in clear text")
        return value.rstrip("/")

    @field_validator("DATABASE_SCHEMA")
    @classmethod
    def _plain_name(cls, value: str) -> str:
        # Never needs quoting. PostgreSQL cuts longer names, and keeps those that start with pg_ for itself.
        if not re.fullmatch(r"(?!pg_)[a-z_][a-z0-9_]{0,62}", value):
            raise ValueError("must be a-z, 0-9 and _, at most 63 of them, not starting with a digit or pg_")
        return value

    @field_validator("SCOUTID_ISSUER", "SCOUTNET_URL")
    @classmethod
    def _no_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("SESSION_SECRET")
    @classmethod
    def _long_enough(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("must be at least 32 characters, because it is what stops forged sessions")
        return value

    @model_validator(mode="after")
    def _one_source_of_people(self) -> "Settings":
        group = (self.SCOUTNET_GROUP_ID, self.SCOUTNET_MEMBERLIST_KEY)
        project = (self.SCOUTNET_PROJECT_ID, self.SCOUTNET_PARTICIPANTS_KEY, self.SCOUTNET_QUESTIONS_KEY)
        if any(group) and any(project):
            raise ValueError("The people come from a group or from a project, so set only the one or the other")
        if any(project) and not all(project):
            raise ValueError(
                "A project needs SCOUTNET_PROJECT_ID, SCOUTNET_PARTICIPANTS_KEY and SCOUTNET_QUESTIONS_KEY"
            )
        if not any(project) and not all(group):
            raise ValueError("SCOUTNET_GROUP_ID and SCOUTNET_MEMBERLIST_KEY are needed, or those of a project")
        if any(project) and self.SCOUTNET_WAITING_LIST:
            raise ValueError("SCOUTNET_WAITING_LIST is for a group, and a project has no such list")
        if any(project) and self.EMAIL_LOGIN:
            raise ValueError("EMAIL_LOGIN does not work with a project yet, only with a group")
        return self

    @model_validator(mode="after")
    def _impersonation_is_safe(self) -> "Settings":
        if self.ALLOW_IMPERSONATION and not self.DEMO:
            raise ValueError("ALLOW_IMPERSONATION needs DEMO, because it goes around every access rule")
        if self.ALLOW_IMPERSONATION and not self.IMPERSONATOR_ROLES:
            raise ValueError("ALLOW_IMPERSONATION needs IMPERSONATOR_ROLES, or nobody could use it")
        if self.SCOUTNET_CACHE_FILE and not self.DEMO:
            raise ValueError("SCOUTNET_CACHE_FILE needs DEMO, because the list in it never changes")
        if self.EMAIL_LOGIN and not (self.SMTP_HOST and self.MAIL_FROM and self.CONTACT_EMAIL):
            raise ValueError("EMAIL_LOGIN needs SMTP_HOST, MAIL_FROM and CONTACT_EMAIL")
        return self

    @property
    def from_project(self) -> bool:
        return bool(self.SCOUTNET_PROJECT_ID)

    @property
    def secure_cookies(self) -> bool:
        return self.PUBLIC_URL.startswith("https://")
