from branding.brand_profile import BrandProfile


GITTERBURG_BRAND = BrandProfile(
    key="gitterburg",
    display_name="Gitterburg",
    asset_directory="gitterburg",
    app_data_environment_variable="GITTERBURG_APP_DATA_DIR",
    app_data_folder="Gitterburg",
    app_data_fallback_folder=".gitterburg",
    release_repository="Gitterburg-Releases",
    setup_asset_prefix="SetUp_Gitterburg",
    update_download_folder="GitterburgUpdates",
    update_helper_filename="Gitterburg_Update_Helper.ps1",
)

