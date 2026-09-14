
from branding import select_brand


def main() -> None:
    """Launch the shared desktop application with Gitterburg branding."""
    select_brand("gitterburg")
    from application_entry import main as application_main

    application_main()


if __name__ == "__main__":
    main()

