-- The pretend clinic's database. SQLite for kit 1 (no install needed).
CREATE TABLE IF NOT EXISTS faq (
  id INTEGER PRIMARY KEY, topic TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS slots (
  id INTEGER PRIMARY KEY, day TEXT NOT NULL, hour INTEGER NOT NULL,
  UNIQUE(day, hour)
);
CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL, slot_id INTEGER NOT NULL UNIQUE,
  treatment TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'booked',
  FOREIGN KEY(slot_id) REFERENCES slots(id)
);
CREATE TABLE IF NOT EXISTS customers (
  id TEXT PRIMARY KEY, name TEXT, private_note TEXT
);
CREATE TABLE IF NOT EXISTS sent_message_ids (
  message_id TEXT PRIMARY KEY
);
