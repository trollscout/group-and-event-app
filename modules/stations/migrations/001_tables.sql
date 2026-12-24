-- Who has come to their station. No row means not yet.
CREATE TABLE stations_arrival (
    -- The place in ROUNDS in camp.py, the first being 0.
    turn smallint NOT NULL,
    member_no integer NOT NULL,
    PRIMARY KEY (turn, member_no)
);
