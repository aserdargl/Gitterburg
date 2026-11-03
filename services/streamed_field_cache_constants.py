"""Constants for memory-bounded streamed field reuse."""

STREAMED_FIELD_CACHE_BUDGET_RATIO = 0.50
STREAMED_FIELD_CACHE_MIN_BYTES = 64 * 1024 * 1024
# Fields stay in RAM up to this size; anything beyond spills to disk.
STREAMED_FIELD_CACHE_RAM_CAP_BYTES = 12 * 1024 * 1024 * 1024
# Safety net for smaller machines: never exceed this share of physical RAM.
STREAMED_FIELD_CACHE_PHYSICAL_RAM_RATIO = 0.50
