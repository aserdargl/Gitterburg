from branding.brand_profile import BrandProfile


KAFES_BRAND = BrandProfile(
    key="kafes",
    display_name="Kafes",
    asset_directory="kafes",
    app_data_environment_variable="KAFES_APP_DATA_DIR",
    app_data_folder="Kafes",
    app_data_fallback_folder=".kafes",
    release_repository="Gitterburg-Releases",
    setup_asset_prefix="SetUp_Kafes",
    update_download_folder="KafesUpdates",
    update_helper_filename="Kafes_Update_Helper.ps1",
)

