-- Порядок задаёт служба. Время на устройстве отправителя может отличаться.
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS tickets (
  request TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, stamp TEXT NOT NULL UNIQUE,
  priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 3), kind TEXT NOT NULL,
  stage TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_files (
  file TEXT PRIMARY KEY, request TEXT NOT NULL REFERENCES tickets(request),
  seq INTEGER NOT NULL, UNIQUE(request,seq)
);
CREATE TABLE IF NOT EXISTS sealed_payloads (
  request TEXT PRIMARY KEY REFERENCES tickets(request), digest TEXT NOT NULL,
  bytes INTEGER NOT NULL CHECK(bytes>0)
);
CREATE TRIGGER IF NOT EXISTS keep_sealed_record BEFORE DELETE ON sealed_payloads
 BEGIN SELECT RAISE(ABORT,'immutable sealed payload'); END;
CREATE TRIGGER IF NOT EXISTS keep_sealed_identity BEFORE UPDATE ON sealed_payloads
 BEGIN SELECT RAISE(ABORT,'immutable sealed identity'); END;
CREATE TABLE IF NOT EXISTS ticket_events (
  id INTEGER PRIMARY KEY, request TEXT, event TEXT NOT NULL, at TEXT NOT NULL,
  receipt INTEGER, detail TEXT
);
CREATE INDEX IF NOT EXISTS ticket_history ON ticket_events(request,id);
CREATE INDEX IF NOT EXISTS ticket_stage_events ON ticket_events(request,event);
CREATE TABLE IF NOT EXISTS ticket_errors (
  digest TEXT PRIMARY KEY, request TEXT, at TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE VIEW IF NOT EXISTS ticket_queue AS
  SELECT r.id,r.received,r.file,coalesce(t.priority,1) priority,t.request,f.seq,r.kind,r.ext
  FROM receipts r LEFT JOIN ticket_files f ON f.file=r.file LEFT JOIN tickets t ON t.request=f.request
  WHERE r.status='queued' AND (t.stage IS NULL OR t.stage<>'staging');
CREATE TRIGGER IF NOT EXISTS keep_ticket BEFORE DELETE ON tickets
 BEGIN SELECT RAISE(ABORT,'immutable ticket'); END;
CREATE TRIGGER IF NOT EXISTS keep_digest BEFORE UPDATE OF request,digest,stamp,priority,kind ON tickets
 BEGIN SELECT RAISE(ABORT,'immutable ticket identity'); END;
COMMIT;
