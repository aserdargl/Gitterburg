"""RAM cap for cached streamed fields: 12 GiB, bounded by physical memory."""

from unittest.mock import patch

from services import streamed_field_cache_policy as policy
from services.streamed_field_cache_constants import STREAMED_FIELD_CACHE_RAM_CAP_BYTES
from services.system_resources import SystemResources

_GIB = 1024 ** 3


def _limit_with_total(total_bytes):
    resources = SystemResources(8, total_bytes, total_bytes // 2)
    with patch.object(policy, "current_system_resources", return_value=resources):
        return policy.streamed_field_cache_limit_bytes()


def test_cap_is_twelve_gib():
    assert STREAMED_FIELD_CACHE_RAM_CAP_BYTES == 12 * _GIB


def test_large_machine_keeps_twelve_gib_in_ram():
    assert _limit_with_total(64 * _GIB) == 12 * _GIB


def test_small_machine_reserves_os_and_active_workers():
    assert _limit_with_total(16 * _GIB) == 3 * _GIB


def test_unknown_physical_memory_uses_small_safe_cache():
    with patch.object(policy, "current_system_resources", side_effect=OSError):
        assert policy.streamed_field_cache_limit_bytes() == 64 * 1024**2


def test_memory_pressure_spills_instead_of_using_minimum_ram():
    resources = SystemResources(32, 64 * _GIB, _GIB)
    with patch.object(policy, "current_system_resources", return_value=resources):
        assert policy.streamed_field_cache_limit_bytes() == 0
