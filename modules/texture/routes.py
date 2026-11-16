"""Specialized page registrations owned by texture."""


def page_routes(exact_route):
    """Contribute routes through the existing host factory."""
    return (
        exact_route('Texture Studio', '_create_texture_studio_page'),
        exact_route('Pattern', '_create_pattern_page'),
    )
