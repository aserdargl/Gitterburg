"""Labels and profile keys for mesh-derived B-Rep products."""

GENERATED_BREP_BACKEND_LABEL = "Mesh-derived B-Rep"
GENERATED_BREP_DESCRIPTION = "Validated B-Rep generated from the committed surface mesh"
GENERATED_BREP_STAGE = "CAD: constructing mesh-derived B-Rep"
GENERATED_BREP_FALLBACK_KEY = "_cad_brep_fallback"
GENERATED_BREP_FAILURE = "CAD B-Rep construction failed: {error}"
GENERATED_BREP_NATIVE_REASON_KEY = "cad_native_fallback_reason"
GENERATED_BREP_REPRESENTATION_KEY = "cad_brep_representation"
GENERATED_BREP_LOOSE_REASON = "Source topology requires independent faceted B-Rep faces."
GENERATED_BREP_DEGENERATE_REASON = "OCCT-resolution sliver faces were retained as boundary vertices and reported."
GENERATED_BREP_MIN_EDGE_MM = 1.0e-7
GENERATED_BREP_MAX_SLIVER_AREA_MM2 = 1.0e-12
