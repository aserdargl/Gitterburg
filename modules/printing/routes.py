"""Specialized page registrations owned by printing."""


def page_routes(exact_route):
    """Contribute routes through the existing host factory."""
    return (
        exact_route('FDM', '_create_fdm_printing_page'),
        exact_route('SLA', '_create_sla_printing_page'),
    )
