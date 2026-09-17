from pathlib import Path


PROJECT_FILE = Path(__file__).parents[1] / "pyproject.toml"
CUDA_13_PACKAGE = "cupy-cuda13x"
CUDA_13_REQUIREMENT = "cupy-cuda13x>=14.2,<15"
LEGACY_CUDA_PACKAGE = "cupy-cuda12x"


def test_cuda_extra_uses_only_cuda_13_package() -> None:
    """Keep the CUDA extra on the CUDA 13 wheel without a legacy fallback."""
    project_text = PROJECT_FILE.read_text(encoding="utf-8")

    assert CUDA_13_REQUIREMENT in project_text
    assert project_text.count(CUDA_13_PACKAGE) == 2
    assert LEGACY_CUDA_PACKAGE not in project_text
