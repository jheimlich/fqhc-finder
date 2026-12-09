-- Daily anonymous counters. Absent fields are '' (not NULL) so identical events share one row.
CREATE TABLE IF NOT EXISTS counts (
  day TEXT NOT NULL,
  event TEXT NOT NULL,
  zip3 TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL DEFAULT '',
  found TEXT NOT NULL DEFAULT '',
  priced TEXT NOT NULL DEFAULT '',
  lang TEXT NOT NULL DEFAULT '',
  n INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, event, zip3, state, found, priced, lang)
);
