"""Specialized page registrations owned by cad."""


def page_routes(exact_route):
    """Contribute routes through the existing host factory."""
    return (
        exact_route('Region Studio', '_create_region_studio_page'),
        exact_route('Contacts', '_create_region_contacts_page'),
    )
