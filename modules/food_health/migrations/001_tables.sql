-- One answer per member: the answers to the form in forms/food_health.yaml, as encrypted JSON.
-- `updated_with` and `updated_address_field` say how it was last changed, which the form shows: ScoutID, or
-- email and which address field.
CREATE TABLE food_health_answer (
    member_no integer PRIMARY KEY,
    answers_encrypted bytea NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by integer NOT NULL,
    updated_with text NOT NULL CHECK (updated_with IN ('scoutid', 'email')),
    updated_address_field text CHECK (updated_address_field IN ('guardian_1', 'guardian_2', 'own'))
);
