CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),
    email TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK(length(email) <= 254),
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user', 'admin')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
CREATE TABLE IF NOT EXISTS stations (
    code TEXT PRIMARY KEY NOT NULL CHECK(length(code) BETWEEN 1 AND 8),
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS trains (
    code TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS train_stops (
    train_code TEXT NOT NULL REFERENCES trains(code),
    position INTEGER NOT NULL CHECK(position > 0),
    station_code TEXT NOT NULL REFERENCES stations(code),
    arrival TEXT,
    arrival_day INTEGER,
    departure TEXT,
    departure_day INTEGER,
    PRIMARY KEY(train_code, position),
    UNIQUE(train_code, station_code),
    CHECK((arrival IS NULL) = (arrival_day IS NULL)),
    CHECK((departure IS NULL) = (departure_day IS NULL)),
    CHECK(arrival_day BETWEEN 0 AND 3),
    CHECK(departure_day BETWEEN 0 AND 3)
);
CREATE INDEX IF NOT EXISTS stops_station ON train_stops(station_code, train_code);
CREATE TABLE IF NOT EXISTS service_days (
    train_code TEXT NOT NULL REFERENCES trains(code),
    weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
    PRIMARY KEY(train_code, weekday)
);
CREATE TABLE IF NOT EXISTS fares (
    train_code TEXT NOT NULL,
    source TEXT NOT NULL,
    destination TEXT NOT NULL,
    travel_class TEXT NOT NULL,
    amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
    PRIMARY KEY(train_code, source, destination, travel_class),
    FOREIGN KEY(train_code, source) REFERENCES train_stops(train_code, station_code) DEFERRABLE INITIALLY DEFERRED,
    FOREIGN KEY(train_code, destination) REFERENCES train_stops(train_code, station_code) DEFERRABLE INITIALLY DEFERRED,
    CHECK(source <> destination)
);
CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    destination TEXT NOT NULL,
    preference TEXT NOT NULL,
    request_json TEXT NOT NULL,
    results_json TEXT NOT NULL,
    fare_paise INTEGER,
    duration_minutes INTEGER,
    changes INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS history_owner ON search_history(user_id, id DESC);
CREATE TABLE IF NOT EXISTS saved_journeys (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    journey_key TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, journey_key)
);
CREATE TABLE IF NOT EXISTS user_preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    travel_class TEXT NOT NULL,
    preference TEXT NOT NULL,
    dark_mode INTEGER NOT NULL CHECK(dark_mode IN (0, 1)),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS import_logs (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    actor_id INTEGER REFERENCES users(id),
    accepted INTEGER NOT NULL CHECK(accepted >= 0),
    rejected INTEGER NOT NULL CHECK(rejected >= 0),
    errors_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
