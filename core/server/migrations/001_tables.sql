-- Who read or changed what about whom. For email sign-in also which address field the link went to,
-- never the address.
CREATE TABLE access_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    actor integer NOT NULL,
    action text NOT NULL CHECK (action IN ('read', 'change', 'impersonate')),
    module text NOT NULL,
    subject integer NOT NULL,
    signed_in_with text NOT NULL CHECK (signed_in_with IN ('scoutid', 'email')),
    address_field text CHECK (address_field IN ('guardian_1', 'guardian_2', 'own'))
);

CREATE INDEX access_log_subject ON access_log (subject, at);

-- Sign-in links not yet used. Neither the secret nor the address is kept: `address_tag` is keyed with the
-- secret, so it says nothing about the address without the link.
CREATE TABLE email_link (
    secret_hash bytea PRIMARY KEY,
    address_tag text NOT NULL,
    member_no integer NOT NULL,
    address_field text NOT NULL CHECK (address_field IN ('guardian_1', 'guardian_2', 'own')),
    expires_at timestamptz NOT NULL
);
