"""Track exact CAD provenance only while the displayed mesh is unchanged."""

from dataclasses import dataclass
from hashlib import sha256

import numpy as np


@dataclass(frozen=True)
class StepNativeSource:
    """Serializable native geometry and the mesh fingerprint it represents."""

    kind: str
    payload: object
    fingerprint: str
    export_metadata: dict | None = None

    def matches(self, vertices, faces) -> bool:
        """Prevent exporting stale native geometry after a mesh edit."""
        return self.fingerprint == mesh_fingerprint(vertices, faces)


def mesh_fingerprint(vertices, faces) -> str:
    """Hash canonical export arrays independently of their storage dtype."""
    digest = sha256()
    for values, dtype in ((vertices, np.float32), (faces, np.int64)):
        array = np.ascontiguousarray(values, dtype=dtype)
        digest.update(str(array.shape).encode("ascii"))
        digest.update(array.tobytes())
    return digest.hexdigest()
