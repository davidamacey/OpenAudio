-- Initialize database tables for OpenAudio
-- AI-powered audio analysis and separation platform
-- Enable UUID extension for PostgreSQL
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ========================================
-- COLLECTIONS TABLE
-- ========================================
-- Collections group related audio files together for batch processing and organization
CREATE TABLE IF NOT EXISTS collections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    description TEXT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for collections
CREATE INDEX IF NOT EXISTS idx_collections_name ON collections(name);
CREATE INDEX IF NOT EXISTS idx_collections_created_at ON collections(created_at);

-- ========================================
-- AUDIO FILES TABLE
-- ========================================
-- Core table storing metadata for uploaded audio files
CREATE TABLE IF NOT EXISTS audio_files (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID NULL REFERENCES collections(id) ON DELETE SET NULL,
    filename VARCHAR(500) NOT NULL,
    original_filename VARCHAR(500) NOT NULL,
    mime_type VARCHAR(100) NOT NULL,
    file_size BIGINT NOT NULL,
    duration_seconds FLOAT NULL,
    sample_rate INTEGER NULL,
    channels INTEGER NULL,
    minio_bucket VARCHAR(255) NOT NULL,
    minio_key VARCHAR(500) NOT NULL,
    -- Alignment for multi-track sync
    alignment_offset_ms INTEGER DEFAULT 0,
    alignment_confirmed BOOLEAN DEFAULT FALSE,
    -- Display ordering within collection
    display_order INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for audio_files
CREATE INDEX IF NOT EXISTS idx_audio_files_collection_id ON audio_files(collection_id);
CREATE INDEX IF NOT EXISTS idx_audio_files_filename ON audio_files(filename);
CREATE INDEX IF NOT EXISTS idx_audio_files_created_at ON audio_files(created_at);
CREATE INDEX IF NOT EXISTS idx_audio_files_mime_type ON audio_files(mime_type);
CREATE INDEX IF NOT EXISTS idx_audio_files_minio_key ON audio_files(minio_key);
CREATE INDEX IF NOT EXISTS idx_audio_files_display_order ON audio_files(collection_id, display_order);

-- ========================================
-- TASKS TABLE
-- ========================================
-- Track async processing tasks (Celery jobs)
CREATE TABLE IF NOT EXISTS tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID NULL REFERENCES collections(id) ON DELETE SET NULL,
    file_id UUID NULL REFERENCES audio_files(id) ON DELETE SET NULL,
    task_type VARCHAR(100) NOT NULL,
    celery_task_id VARCHAR(255) NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    progress FLOAT DEFAULT 0.0,
    message TEXT NULL,
    params JSONB NULL,
    result JSONB NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE NULL,
    -- Constraints
    CONSTRAINT tasks_status_check CHECK (status IN ('pending', 'queued', 'processing', 'completed', 'failed', 'cancelled'))
);

-- Indexes for tasks
CREATE INDEX IF NOT EXISTS idx_tasks_collection_id ON tasks(collection_id);
CREATE INDEX IF NOT EXISTS idx_tasks_file_id ON tasks(file_id);
CREATE INDEX IF NOT EXISTS idx_tasks_celery_task_id ON tasks(celery_task_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_task_type ON tasks(task_type);
CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at);

-- ========================================
-- SPEAKERS TABLE
-- ========================================
-- Speaker profiles detected via diarization
CREATE TABLE IF NOT EXISTS speakers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID NULL REFERENCES collections(id) ON DELETE SET NULL,
    global_speaker_id VARCHAR(100) NULL,
    label VARCHAR(255) NOT NULL,
    color VARCHAR(20) NULL,
    total_duration_seconds FLOAT DEFAULT 0.0,
    file_count INTEGER DEFAULT 0,
    opensearch_indexed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for speakers
CREATE INDEX IF NOT EXISTS idx_speakers_collection_id ON speakers(collection_id);
CREATE INDEX IF NOT EXISTS idx_speakers_global_speaker_id ON speakers(global_speaker_id);
CREATE INDEX IF NOT EXISTS idx_speakers_label ON speakers(label);
CREATE INDEX IF NOT EXISTS idx_speakers_opensearch_indexed ON speakers(opensearch_indexed);

-- ========================================
-- SPEAKER SEGMENTS TABLE
-- ========================================
-- Time-aligned speaker segments within audio files
CREATE TABLE IF NOT EXISTS speaker_segments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID NOT NULL REFERENCES audio_files(id) ON DELETE CASCADE,
    speaker_id UUID NOT NULL REFERENCES speakers(id) ON DELETE CASCADE,
    start_time FLOAT NOT NULL,
    end_time FLOAT NOT NULL,
    confidence FLOAT NULL,
    is_overlap BOOLEAN DEFAULT FALSE
);

-- Indexes for speaker_segments
CREATE INDEX IF NOT EXISTS idx_speaker_segments_file_id ON speaker_segments(file_id);
CREATE INDEX IF NOT EXISTS idx_speaker_segments_speaker_id ON speaker_segments(speaker_id);
CREATE INDEX IF NOT EXISTS idx_speaker_segments_time_range ON speaker_segments(file_id, start_time, end_time);
CREATE INDEX IF NOT EXISTS idx_speaker_segments_is_overlap ON speaker_segments(is_overlap) WHERE is_overlap = TRUE;

-- ========================================
-- OVERLAP REGIONS TABLE
-- ========================================
-- Regions where multiple speakers are talking simultaneously
CREATE TABLE IF NOT EXISTS overlap_regions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID NOT NULL REFERENCES audio_files(id) ON DELETE CASCADE,
    start_time FLOAT NOT NULL,
    end_time FLOAT NOT NULL,
    speaker_ids UUID[] NOT NULL
);

-- Indexes for overlap_regions
CREATE INDEX IF NOT EXISTS idx_overlap_regions_file_id ON overlap_regions(file_id);
CREATE INDEX IF NOT EXISTS idx_overlap_regions_time_range ON overlap_regions(file_id, start_time, end_time);

-- ========================================
-- AUDIO METRICS TABLE
-- ========================================
-- Detailed audio analysis metrics per file
CREATE TABLE IF NOT EXISTS audio_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID NOT NULL UNIQUE REFERENCES audio_files(id) ON DELETE CASCADE,
    -- Codec and format info
    codec VARCHAR(50) NULL,
    bit_depth INTEGER NULL,
    bitrate INTEGER NULL,
    -- Loudness metrics (EBU R128)
    loudness_lufs FLOAT NULL,
    loudness_range FLOAT NULL,
    peak_dbfs FLOAT NULL,
    rms_dbfs FLOAT NULL,
    dynamic_range FLOAT NULL,
    -- Content analysis
    speech_percentage FLOAT NULL,
    silence_percentage FLOAT NULL,
    overlap_percentage FLOAT NULL,
    total_overlap_duration FLOAT NULL,
    -- Music analysis
    bpm FLOAT NULL,
    key VARCHAR(10) NULL,
    scale VARCHAR(20) NULL,
    -- Timestamp
    analyzed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for audio_metrics
CREATE INDEX IF NOT EXISTS idx_audio_metrics_file_id ON audio_metrics(file_id);
CREATE INDEX IF NOT EXISTS idx_audio_metrics_bpm ON audio_metrics(bpm) WHERE bpm IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_audio_metrics_key ON audio_metrics(key) WHERE key IS NOT NULL;

-- ========================================
-- SOUND EVENTS TABLE
-- ========================================
-- Detected sound events (YAMNet classifications)
CREATE TABLE IF NOT EXISTS sound_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id UUID NOT NULL REFERENCES audio_files(id) ON DELETE CASCADE,
    label VARCHAR(255) NOT NULL,
    yamnet_class_id INTEGER NULL,
    confidence FLOAT NOT NULL,
    start_time FLOAT NOT NULL,
    end_time FLOAT NOT NULL
);

-- Indexes for sound_events
CREATE INDEX IF NOT EXISTS idx_sound_events_file_id ON sound_events(file_id);
CREATE INDEX IF NOT EXISTS idx_sound_events_label ON sound_events(label);
CREATE INDEX IF NOT EXISTS idx_sound_events_confidence ON sound_events(confidence);
CREATE INDEX IF NOT EXISTS idx_sound_events_time_range ON sound_events(file_id, start_time, end_time);
CREATE INDEX IF NOT EXISTS idx_sound_events_yamnet_class ON sound_events(yamnet_class_id) WHERE yamnet_class_id IS NOT NULL;

-- ========================================
-- SEPARATION RESULTS TABLE
-- ========================================
-- Audio source separation results (SAM-Audio outputs)
CREATE TABLE IF NOT EXISTS separation_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    file_id UUID NOT NULL REFERENCES audio_files(id) ON DELETE CASCADE,
    model_name VARCHAR(100) NOT NULL,
    description TEXT NULL,
    -- Stems stored as JSONB with minio keys and metadata
    -- Format: [{"name": "vocals", "minio_key": "...", "duration": 120.5}, ...]
    stems JSONB NOT NULL DEFAULT '[]'::jsonb,
    start_time FLOAT NULL,
    end_time FLOAT NULL
);

-- Indexes for separation_results
CREATE INDEX IF NOT EXISTS idx_separation_results_task_id ON separation_results(task_id);
CREATE INDEX IF NOT EXISTS idx_separation_results_file_id ON separation_results(file_id);
CREATE INDEX IF NOT EXISTS idx_separation_results_model_name ON separation_results(model_name);

-- ========================================
-- EXPORTS TABLE
-- ========================================
-- Export job results and download links
CREATE TABLE IF NOT EXISTS exports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    collection_id UUID NULL REFERENCES collections(id) ON DELETE SET NULL,
    name VARCHAR(255) NOT NULL,
    export_type VARCHAR(50) NOT NULL,
    -- Export parameters and options
    params JSONB NULL,
    -- MinIO storage location
    minio_key VARCHAR(500) NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for exports
CREATE INDEX IF NOT EXISTS idx_exports_collection_id ON exports(collection_id);
CREATE INDEX IF NOT EXISTS idx_exports_export_type ON exports(export_type);
CREATE INDEX IF NOT EXISTS idx_exports_created_at ON exports(created_at);

-- ========================================
-- ADDITIONAL UTILITY TABLES
-- ========================================

-- System settings table for global configuration
CREATE TABLE IF NOT EXISTS system_settings (
    id SERIAL PRIMARY KEY,
    key VARCHAR(100) UNIQUE NOT NULL,
    value TEXT,
    description TEXT,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Index for fast key lookups
CREATE INDEX IF NOT EXISTS idx_system_settings_key ON system_settings(key);

-- Seed default system settings
INSERT INTO system_settings (key, value, description) VALUES
    ('separation.default_model', 'sam-audio-base', 'Default SAM-Audio model size for separation tasks'),
    ('separation.chunk_duration', '25', 'Audio chunk duration in seconds for processing'),
    ('diarization.min_speakers', '1', 'Minimum number of speakers for diarization'),
    ('diarization.max_speakers', '20', 'Maximum number of speakers for diarization'),
    ('analysis.yamnet_threshold', '0.5', 'Confidence threshold for YAMNet sound event detection'),
    ('analysis.enable_bpm', 'true', 'Enable BPM detection for audio files'),
    ('analysis.enable_key', 'true', 'Enable musical key detection for audio files'),
    ('storage.default_bucket', 'openaudio', 'Default MinIO bucket for file storage'),
    ('search.embedding_model', 'all-MiniLM-L6-v2', 'Embedding model for semantic search'),
    ('search.embedding_dimension', '384', 'Embedding vector dimension')
ON CONFLICT (key) DO NOTHING;

-- ========================================
-- TRIGGER FUNCTIONS
-- ========================================

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Apply update trigger to collections
DROP TRIGGER IF EXISTS update_collections_updated_at ON collections;
CREATE TRIGGER update_collections_updated_at
    BEFORE UPDATE ON collections
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ========================================
-- VIEWS FOR COMMON QUERIES
-- ========================================

-- View: Collection summary with file counts and total duration
CREATE OR REPLACE VIEW collection_summary AS
SELECT
    c.id,
    c.name,
    c.description,
    c.created_at,
    c.updated_at,
    COUNT(af.id) AS file_count,
    COALESCE(SUM(af.duration_seconds), 0) AS total_duration_seconds,
    COALESCE(SUM(af.file_size), 0) AS total_file_size
FROM collections c
LEFT JOIN audio_files af ON c.id = af.collection_id
GROUP BY c.id, c.name, c.description, c.created_at, c.updated_at;

-- View: Audio file with metrics
CREATE OR REPLACE VIEW audio_file_with_metrics AS
SELECT
    af.*,
    am.codec,
    am.bit_depth,
    am.bitrate,
    am.loudness_lufs,
    am.loudness_range,
    am.peak_dbfs,
    am.rms_dbfs,
    am.dynamic_range,
    am.speech_percentage,
    am.silence_percentage,
    am.overlap_percentage,
    am.bpm,
    am.key,
    am.scale,
    am.analyzed_at
FROM audio_files af
LEFT JOIN audio_metrics am ON af.id = am.file_id;

-- View: Speaker with segment statistics
CREATE OR REPLACE VIEW speaker_with_stats AS
SELECT
    s.*,
    COUNT(ss.id) AS segment_count,
    COALESCE(SUM(ss.end_time - ss.start_time), 0) AS total_speaking_time,
    AVG(ss.confidence) AS avg_confidence
FROM speakers s
LEFT JOIN speaker_segments ss ON s.id = ss.speaker_id
GROUP BY s.id;

-- ========================================
-- COMMENTS FOR DOCUMENTATION
-- ========================================

COMMENT ON TABLE collections IS 'Groups of related audio files for batch processing';
COMMENT ON TABLE audio_files IS 'Core audio file metadata and storage references';
COMMENT ON TABLE tasks IS 'Async processing tasks tracked via Celery';
COMMENT ON TABLE speakers IS 'Speaker profiles detected via diarization';
COMMENT ON TABLE speaker_segments IS 'Time-aligned speaker segments within audio files';
COMMENT ON TABLE overlap_regions IS 'Regions where multiple speakers talk simultaneously';
COMMENT ON TABLE audio_metrics IS 'Detailed audio analysis metrics (loudness, BPM, key, etc.)';
COMMENT ON TABLE sound_events IS 'Detected sound events via YAMNet classification';
COMMENT ON TABLE separation_results IS 'Audio source separation results from SAM-Audio';
COMMENT ON TABLE exports IS 'Export job results and download references';
COMMENT ON TABLE system_settings IS 'Global system configuration key-value store';

COMMENT ON COLUMN audio_files.alignment_offset_ms IS 'Millisecond offset for multi-track time alignment';
COMMENT ON COLUMN audio_files.alignment_confirmed IS 'Whether alignment has been user-verified';
COMMENT ON COLUMN speakers.global_speaker_id IS 'Cross-file speaker identity for re-identification';
COMMENT ON COLUMN speakers.opensearch_indexed IS 'Whether speaker embedding is indexed in OpenSearch';
COMMENT ON COLUMN audio_metrics.loudness_lufs IS 'Integrated loudness in LUFS (EBU R128)';
COMMENT ON COLUMN sound_events.yamnet_class_id IS 'YAMNet AudioSet class ID (0-520)';
COMMENT ON COLUMN separation_results.stems IS 'JSON array of separated audio stems with MinIO keys';
