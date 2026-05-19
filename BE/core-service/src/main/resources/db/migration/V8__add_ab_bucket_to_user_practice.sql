-- Track 2 (2026-05-19) — surface_policy request-level A/B split bucket.
--
-- speech-worker stamps `abBucket` ∈ {"A","B","off"} on every SpeechResponse
-- (see BE/speech-worker/app/core/pipeline.py:_ab_bucket_for_request).
-- ai-service echoes that value forward on the bookmark/retry write path so
-- core-service can persist it on UserPractice. The column powers reward
-- analysis: bookmark_count / utterance_count per bucket via
-- BE/speech-worker/scripts/ab_report.py (DB query mode).
--
-- nullable + no default — pre-rollout rows stay NULL and analysis filters
-- WHERE ab_bucket IN ('A','B') to exclude them cleanly. Length 8 leaves
-- headroom for future bucket schemes (e.g. "A1"/"B1"/"control") without
-- another migration.
ALTER TABLE user_practices
    ADD COLUMN ab_bucket varchar(8) NULL;

-- Cheap index — only A/B rows participate in reward queries; "off" and NULL
-- are dropped by the WHERE clause so the partial index keeps it small.
CREATE INDEX IF NOT EXISTS idx_user_practices_ab_bucket
    ON user_practices (ab_bucket)
    WHERE ab_bucket IN ('A', 'B');
