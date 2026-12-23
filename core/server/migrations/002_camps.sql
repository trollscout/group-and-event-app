-- The group's camps, and where to read who takes part. The participants themselves are never kept here.
-- `source` is a Google sheet or a project in Scoutnet, and `key_encrypted` is the project's API key.
CREATE TABLE camp (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL,
    starts_on date NOT NULL,
    ends_on date NOT NULL CHECK (ends_on >= starts_on),
    source jsonb NOT NULL,
    key_encrypted bytea
);
