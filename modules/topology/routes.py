"""Specialized page registrations owned by topology."""


def page_routes(exact_route):
    """Contribute routes through the existing host factory."""
    return (
        exact_route('Topology Optimization', '_create_topology_page'),
    )
