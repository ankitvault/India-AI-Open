PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS shipments (
    id TEXT PRIMARY KEY,
    awb TEXT NOT NULL,
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    customer_language TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'started',
    opted_out INTEGER NOT NULL DEFAULT 0,
    human_takeover INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('inbound', 'outbound')),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);

CREATE TABLE IF NOT EXISTS actions (
    id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL,
    action_type TEXT NOT NULL,
    status TEXT NOT NULL,
    idempotency_key TEXT,
    payload_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS opt_outs (
    shipment_id TEXT PRIMARY KEY,
    opted_out_at TEXT NOT NULL,
    source TEXT NOT NULL,
    FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS timeline_events (
    id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    details TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE UNIQUE INDEX IF NOT EXISTS action_key ON actions(idempotency_key);
CREATE INDEX IF NOT EXISTS shipment_history ON timeline_events(shipment_id, created_at);

CREATE TABLE IF NOT EXISTS chat_context (
    id TEXT PRIMARY KEY REFERENCES conversations(id),
    lang TEXT NOT NULL,
    city TEXT NOT NULL,
    draft TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS by_shipment ON conversations(shipment_id);
CREATE INDEX IF NOT EXISTS transcript ON messages(conversation_id, direction);
CREATE INDEX IF NOT EXISTS shipment_actions ON actions(shipment_id);
CREATE TABLE IF NOT EXISTS shipment_metadata (
    id TEXT PRIMARY KEY REFERENCES shipments(id),
    brand TEXT NOT NULL,
    attempted_at TEXT
);
CREATE TABLE IF NOT EXISTS reminders (
    conversation_id TEXT PRIMARY KEY REFERENCES conversations(id),
    sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
