CREATE TABLE xau_candles (
    interval TEXT NOT NULL CHECK (interval IN ('5', '15', '60')),
    time INTEGER NOT NULL,
    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
    observed_at INTEGER NOT NULL,
    PRIMARY KEY (interval, time)
);
CREATE TABLE xau_sync (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    updated_at INTEGER NOT NULL DEFAULT 0,
    lease_until INTEGER NOT NULL DEFAULT 0
);
INSERT INTO xau_sync (id) VALUES (1);
