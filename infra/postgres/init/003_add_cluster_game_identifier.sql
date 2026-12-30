-- Production has this column, but it was never added here, so a fresh install had
-- no clusters.game_identifier and could not store a story (found 29 Dec 2026).
ALTER TABLE clusters ADD COLUMN IF NOT EXISTS game_identifier VARCHAR(20);
CREATE INDEX IF NOT EXISTS ix_clusters_game_identifier ON clusters(game_identifier);
