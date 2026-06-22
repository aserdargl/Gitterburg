from __future__ import annotations


GITHUB_OWNER = "aserdargl"
GITHUB_REPO = "Gitterburg-Releases"
SETUP_ASSET_PREFIX = "SetUp_Gitterburg"
INSTALLER_DOWNLOAD_CHUNK_SIZE = 1024 * 1024
INSTALLER_DOWNLOAD_TIMEOUT_SECONDS = 30.0
PARTIAL_DOWNLOAD_SUFFIX = ".part"
LATEST_RELEASE_API = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)

