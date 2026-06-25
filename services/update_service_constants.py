from __future__ import annotations


GITHUB_OWNER = "aserdargl"
GITHUB_REPO = "Gitterburg-Releases"
SETUP_ASSET_PREFIX = "SetUp_Gitterburg"
UPDATE_DOWNLOAD_DIR = "GitterburgUpdates"
PARTIAL_DOWNLOAD_SUFFIX = ".part"
UPDATE_INSTALLER_CLEANUP_PATTERNS = (
    f"*{SETUP_ASSET_PREFIX}*.exe",
    f"*{SETUP_ASSET_PREFIX}*.exe{PARTIAL_DOWNLOAD_SUFFIX}",
)
INSTALLER_DOWNLOAD_CHUNK_SIZE = 1024 * 1024
INSTALLER_DOWNLOAD_TIMEOUT_SECONDS = 30.0
LATEST_RELEASE_API = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)

