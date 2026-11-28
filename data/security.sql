-- Lock the tables from Supabase's public REST API (anon / authenticated roles).
-- The app connects as the database owner, which is not affected by RLS.
-- No policies on purpose: nothing is readable through the Data API.
ALTER TABLE markets ENABLE ROW LEVEL SECURITY;
ALTER TABLE deals ENABLE ROW LEVEL SECURITY;
ALTER TABLE clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE call_summaries ENABLE ROW LEVEL SECURITY;
CREATE INDEX IF NOT EXISTS feedback_client_idx ON feedback (client_id, created_at, id);
CREATE INDEX IF NOT EXISTS call_summaries_client_idx ON call_summaries (client_id, call_date);
