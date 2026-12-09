-- Runs once, only when the dev database volume is first created.
-- The app's migrations should also run CREATE EXTENSION IF NOT EXISTS so the external prod DB gets them too.
CREATE EXTENSION IF NOT EXISTS vector;    -- pgvector: embeddings for semantic product matching
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- trigram fuzzy matching of receipt line texts
CREATE EXTENSION IF NOT EXISTS unaccent;  -- accent/umlaut-insensitive text normalization
