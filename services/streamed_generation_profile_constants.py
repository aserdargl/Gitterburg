"""Profile keys for streamed generation stages."""

STREAM_FINALIZATION_SECONDS_KEY = "stream_finalization_seconds"
STREAM_FIELD_CACHE_BYTES_KEY = "stream_field_cache_bytes"
STREAM_FIELD_CACHE_HITS_KEY = "stream_field_cache_hits"
STREAM_FIELD_CACHE_MISSES_KEY = "stream_field_cache_misses"
STREAM_PERSISTENT_CACHE_HITS_KEY = "stream_persistent_cache_hits"
STREAM_PERSISTENT_CACHE_MISSES_KEY = "stream_persistent_cache_misses"
STREAM_PERSISTENT_CACHE_BYTES_KEY = "stream_persistent_cache_bytes"
STREAM_MESH_SECONDS_KEY = "stream_mesh_seconds"
STREAM_PLAN_SECONDS_KEY = "stream_plan_seconds"
STREAM_THRESHOLD_SECONDS_KEY = "stream_threshold_seconds"
STREAM_TOTAL_SECONDS_KEY = "total"
GRADIENT_FIELD_SECONDS_KEY = "gradient_field_seconds"
GRADIENT_THRESHOLD_SECONDS_KEY = "gradient_threshold_seconds"
GRADIENT_SIGNED_SECONDS_KEY = "gradient_signed_seconds"
GRADIENT_MESH_EXTRACT_SECONDS_KEY = "gradient_mesh_extract_seconds"
GRADIENT_MESH_STITCH_SECONDS_KEY = "gradient_mesh_stitch_seconds"
GRADIENT_VIEW_SECONDS_KEY = "gradient_view_seconds"
GRADIENT_SAMPLE_CACHE_HITS_KEY = "gradient_sample_cache_hits"
GRADIENT_SAMPLE_CACHE_MISSES_KEY = "gradient_sample_cache_misses"
GRADIENT_SAMPLE_CACHE_BYTES_KEY = "gradient_sample_cache_bytes"
GRADIENT_PROFILE_COUNTER_KEYS = (
    GRADIENT_SAMPLE_CACHE_HITS_KEY,
    GRADIENT_SAMPLE_CACHE_MISSES_KEY,
    GRADIENT_SAMPLE_CACHE_BYTES_KEY,
)
GRADIENT_PROFILE_SECONDS_KEYS = (
    GRADIENT_FIELD_SECONDS_KEY,
    GRADIENT_THRESHOLD_SECONDS_KEY,
    GRADIENT_SIGNED_SECONDS_KEY,
    GRADIENT_MESH_EXTRACT_SECONDS_KEY,
    GRADIENT_MESH_STITCH_SECONDS_KEY,
    GRADIENT_VIEW_SECONDS_KEY,
)
