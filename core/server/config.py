"""Settings, read from the environment. `.env.example` describes each one."""

from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Pictures a browser shows. The suffix gives the type the logo is served as.
LOGO_TYPES = (".png", ".svg", ".jpg", ".jpeg", ".webp")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    PUBLIC_URL: str
    GROUP_NAME: str
    # The group's logo, shown beside its name. Not in the image, so that one image serves every group.
    LOGO_FILE: Path | None = None
    # A folder with the group's own forms, named as the modules: food_health.yaml. Outside the image too.
    CONTENT_DIR: Path | None = None
    # NoDecode lets these be written as "a,b" instead of JSON. No default, so each installation names its own.
    MODULES: Annotated[list[str], NoDecode]
    # On until someone turns it off, so an installation has to opt in to real data.
    DEMO: bool = True
    # Records who read or changed what about whom. On unless someone turns it off.
    ACCESS_LOG: bool = True
    ALLOW_IMPERSONATION: bool = False
    IMPERSONATOR_ROLES: Annotated[list[str], NoDecode] = []

    DATABASE_URL: str
    SESSION_SECRET: str
    ENCRYPTION_KEYS: Annotated[list[str], NoDecode]

    SCOUTID_ISSUER: str
    SCOUTID_CLIENT_ID: str
    SCOUTID_CLIENT_SECRET: str

    SCOUTNET_URL: str = "https://www.scoutnet.se"
    SCOUTNET_GROUP_ID: str
    SCOUTNET_MEMBERLIST_KEY: str
    # Lets those on the group's waiting list sign in too. Off until someone turns it on.
    SCOUTNET_WAITING_LIST: bool = False
    # Keeps the member list in this file and reads it from there instead of from Scoutnet. Only for development.
    SCOUTNET_CACHE_FILE: Path | None = None

    # The key file of a Google service account, for camps whose sign-up is a Google sheet. None leaves sheets out.
    GOOGLE_SERVICE_ACCOUNT_FILE: Path | None = None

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

    @field_validator("SCOUTID_ISSUER", "SCOUTNET_URL")
    @classmethod
    def _no_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("LOGO_FILE", "CONTENT_DIR", "GOOGLE_SERVICE_ACCOUNT_FILE", mode="before")
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        # `.env.example` leaves them empty, which would otherwise mean the current folder.
        return value or None

    @field_validator("GOOGLE_SERVICE_ACCOUNT_FILE")
    @classmethod
    def _file(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_file():
            raise ValueError(f"there is no file {value}")
        return value

    @field_validator("LOGO_FILE")
    @classmethod
    def _picture(cls, value: Path | None) -> Path | None:
        # Checked at start, so a wrong path stops the app instead of leaving every page without its logo.
        if value is not None and not value.is_file():
            raise ValueError(f"there is no file {value}")
        if value is not None and value.suffix.lower() not in LOGO_TYPES:
            raise ValueError(f"must be one of {', '.join(LOGO_TYPES)}")
        return value

    @field_validator("CONTENT_DIR")
    @classmethod
    def _folder(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_dir():
            raise ValueError(f"there is no folder {value}")
        return value

    @field_validator("SESSION_SECRET")
    @classmethod
    def _long_enough(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("must be at least 32 characters, because it is what stops forged sessions")
        return value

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
    def secure_cookies(self) -> bool:
        return self.PUBLIC_URL.startswith("https://")
