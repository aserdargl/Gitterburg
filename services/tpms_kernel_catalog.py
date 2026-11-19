from constants import TPMS_BATWING_NAME, TPMS_C_I2_Y_NAME, TPMS_MANTA_NAME
from core.tpms_nodal_fields import BATWING_COEFFICIENTS, MANTA_COEFFICIENTS


TPMS_STRUCTURE_CODES = {
    "Gyroid": 0,
    "S. Primitive": 1,
    "S. Diamond Surface": 2,
    "S. Diamond": 3,
    "Neovius": 4,
    "Lidinoid": 5,
    "IWP": 6,
    "FRD": 7,
    "PMY": 8,
    "Fischer Koch S": 9,
    "Fischer Koch Y": 10,
    "Split P": 11,
    "Tubular P": 12,
    "Tubular G": 13,
    "Schwarz CLP": 14,
    "Lonsdaleite": 15,
    "Octo": 16,
    "Schwarz H": 17,
    "KP Minimal": 18,
    TPMS_BATWING_NAME: 19,
    TPMS_MANTA_NAME: 20,
    TPMS_C_I2_Y_NAME: 21,
}

TPMS_STRUCTURES = frozenset(TPMS_STRUCTURE_CODES)


# Shared switch cases for CUDA and OpenCL. Compute third harmonics from cos(x)
# so both kernels can reuse the same float expression.
TPMS_NODAL_KERNEL_CASES = f"""
        case {TPMS_STRUCTURE_CODES[TPMS_BATWING_NAME]}:
        case {TPMS_STRUCTURE_CODES[TPMS_MANTA_NAME]}: {{
            const float c3x = cx*(4.0f*cx*cx - 3.0f);
            const float c3y = cy*(4.0f*cy*cy - 3.0f);
            const float c3z = cz*(4.0f*cz*cz - 3.0f);
            const float batwing[] = {{{", ".join(f"{c}f" for c in BATWING_COEFFICIENTS)}}};
            const float manta[] = {{{", ".join(f"{c}f" for c in MANTA_COEFFICIENTS)}}};
            const float* c = structure == {TPMS_STRUCTURE_CODES[TPMS_BATWING_NAME]} ? batwing : manta;
            value = c[0]*(cx + cy + cz)
                + c[1]*cx*cy*cz
                + c[2]*(cx*(c2y+c2z) + cy*(c2x+c2z) + cz*(c2x+c2y))
                + c[3]*(c3x+c3y+c3z)
                + c[4]*(cx*c2y*c2z + cy*c2x*c2z + cz*c2x*c2y)
                + c[5]*(c3x*cy*cz + c3y*cx*cz + c3z*cx*cy)
                + c[6]*(c3x*(c2y+c2z) + c3y*(c2x+c2z) + c3z*(c2x+c2y));
            break;
        }}
        case {TPMS_STRUCTURE_CODES[TPMS_C_I2_Y_NAME]}:
            value = 2.0f*(s2x*cy*sz + sx*s2y*cz + cx*sy*s2z)
                + c2x*c2y + c2y*c2z + c2x*c2z;
            break;
"""

