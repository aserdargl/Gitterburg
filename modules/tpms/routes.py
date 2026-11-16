"""Specialized page registrations owned by tpms."""


def page_routes(exact_route):
    """Contribute routes through the existing host factory."""
    return (
        exact_route('Gyroid-Diamond Morphing', '_create_morph_page'),
        exact_route('Custom Field', '_create_custom_field_page'),
    )
