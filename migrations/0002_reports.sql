-- "Report a wrong price" / "send us your schedule" (functions/api/report.js). A person reviews each one
-- (scripts/reports.py); resolving erases the email. No IP, user agent or cookie is stored.
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL,
  oid TEXT NOT NULL,
  kind TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  lang TEXT NOT NULL DEFAULT 'en',
  status TEXT NOT NULL DEFAULT 'open',
  resolved TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS reports_day_oid ON reports (day, oid);
CREATE INDEX IF NOT EXISTS reports_status ON reports (status);
