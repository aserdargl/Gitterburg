from __future__ import annotations

from branding import active_brand

GITHUB_OWNER = "aserdargl"
GITHUB_REPO = active_brand().release_repository
SETUP_ASSET_PREFIX = active_brand().setup_asset_prefix
UPDATE_DOWNLOAD_DIR = active_brand().update_download_folder
PARTIAL_DOWNLOAD_SUFFIX = ".part"
UPDATE_INSTALLER_CLEANUP_PATTERNS = (
    "* Gitterburg.exe",
    f"* Gitterburg.exe{PARTIAL_DOWNLOAD_SUFFIX}",
    f"*{SETUP_ASSET_PREFIX}*.exe",
    f"*{SETUP_ASSET_PREFIX}*.exe{PARTIAL_DOWNLOAD_SUFFIX}",
)
INSTALLER_DOWNLOAD_CHUNK_SIZE = 1024 * 1024
INSTALLER_DOWNLOAD_TIMEOUT_SECONDS = 30.0
UPDATE_HELPER_POWERSHELL = "powershell.exe"
UPDATE_HELPER_SCRIPT_NAME = active_brand().update_helper_filename
UPDATE_HELPER_WAIT_SECONDS = 120
UPDATE_HELPER_POLL_MILLISECONDS = 500
LATEST_RELEASE_API = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)

