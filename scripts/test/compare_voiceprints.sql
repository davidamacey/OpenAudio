-- Whether two speaker models make the same voiceprints: the measurement behind COMPATIBLE_VOICEPRINTS in
-- backend/app/analysis/voice_space.py. Run it twice with the same command, before and after the recordings are
-- analysed with the other model:
--
--   docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"' < scripts/test/compare_voiceprints.sql
--
-- The first run keeps the voiceprints of now in the table voice_before. The second lists every speaker of either
-- model with the speaker of the other who talks most at the same times, and the cosine of the two. A pair of
-- models is compatible when at least five recordings are listed and every cosine is 0.99 or more; an empty cosine
-- is a speaker the other model has no voiceprint of. Then: DROP TABLE voice_before;

CREATE TABLE IF NOT EXISTS voice_before AS
SELECT s.recording_id, s.id AS speaker_id, s.embedding, m.model_key || '@' || m.revision AS model, a.start_s, a.end_s
FROM speakers s
JOIN analysis_runs r ON r.id = s.run_id AND r.is_current
JOIN model_versions m ON m.id = r.model_version_id
JOIN annotations a ON a.speaker_id = s.id AND a.layer = 'speaker' AND a.source = 'model'
WHERE s.embedding IS NOT NULL;

WITH now_ AS (
    SELECT s.recording_id, s.id AS speaker_id, s.embedding, m.model_key || '@' || m.revision AS model, a.start_s, a.end_s
    FROM speakers s
    JOIN analysis_runs r ON r.id = s.run_id AND r.is_current
    JOIN model_versions m ON m.id = r.model_version_id
    JOIN annotations a ON a.speaker_id = s.id AND a.layer = 'speaker' AND a.source = 'model'
    WHERE s.embedding IS NOT NULL
      AND EXISTS (SELECT FROM voice_before b
                  WHERE b.recording_id = s.recording_id AND b.model <> m.model_key || '@' || m.revision)
), together AS (
    SELECT b.recording_id, b.speaker_id AS before_id, n.speaker_id AS now_id,
           sum(least(b.end_s, n.end_s) - greatest(b.start_s, n.start_s)) AS seconds,
           1 - (min(b.embedding::text)::vector <=> min(n.embedding::text)::vector) AS cosine
    FROM voice_before b
    JOIN now_ n ON n.recording_id = b.recording_id AND n.start_s < b.end_s AND n.end_s > b.start_s
    GROUP BY b.recording_id, b.speaker_id, n.speaker_id
), everyone AS (
    SELECT DISTINCT 'before' AS side, recording_id, speaker_id, model FROM voice_before
    WHERE recording_id IN (SELECT recording_id FROM now_)
    UNION
    SELECT DISTINCT 'now', recording_id, speaker_id, model FROM now_
)
SELECT e.recording_id, e.side, e.model, e.speaker_id, best.seconds, best.cosine
FROM everyone e
LEFT JOIN LATERAL (
    SELECT t.seconds, t.cosine FROM together t
    WHERE CASE e.side WHEN 'before' THEN t.before_id ELSE t.now_id END = e.speaker_id
    ORDER BY t.seconds DESC LIMIT 1
) best ON true
ORDER BY e.recording_id, e.side, e.speaker_id;
