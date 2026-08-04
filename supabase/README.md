# Supabase setup

1. Create a Supabase project and open **SQL Editor**.
2. Paste and run `supabase/schema.sql`. It is idempotent and creates the private `nuic-agent-data` bucket plus server-only tables.
3. Confirm the bucket's **Public bucket** setting is off.
4. Copy the Project URL and a server-side secret/service-role key into Streamlit Secrets. Never place the key in Git, browser code, logs, or a public environment.
5. Keep Row Level Security enabled and do not add anonymous read policies for regulatory objects.

Re-running the SQL preserves existing rows and objects. Schema removal and destructive migrations are intentionally not included.
