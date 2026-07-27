from core.research_lattice_graphs import (
    bcc_z_edges,
    diamond_edges,
    fcc_z_edges,
    kagome_type_edges,
    kelvin_edges,
    pyramidal_edges,
    rhombic_dodecahedron_edges,
    tetrahedral_edges,
    x_braced_cubic_edges,
)


CLASSIC_LATTICE_STRUCTURES = ("BCC", "FCC", "Octet Truss", "Cubic")
RESEARCH_LATTICE_EDGE_FACTORIES = {
    "BCC-Z": bcc_z_edges,
    "FCC-Z": fcc_z_edges,
    "Diamond Truss": diamond_edges,
    "Kelvin Cell": kelvin_edges,
    "Rhombic Dodecahedron": rhombic_dodecahedron_edges,
    "Tetrahedral Truss": tetrahedral_edges,
    "X-Braced Cubic": x_braced_cubic_edges,
    "Pyramidal Lattice": pyramidal_edges,
    "Kagome-type Lattice": kagome_type_edges,
}
LATTICE_STRUCTURE_CODES = {
    name: index
    for index, name in enumerate(
        (*CLASSIC_LATTICE_STRUCTURES, *RESEARCH_LATTICE_EDGE_FACTORIES)
    )
}
LATTICE_STRUCTURES = frozenset(LATTICE_STRUCTURE_CODES)


def research_lattice_edges(name: str):
    """Return the immutable edge catalog for one research lattice."""
    factory = RESEARCH_LATTICE_EDGE_FACTORIES.get(name)
    return () if factory is None else factory()

