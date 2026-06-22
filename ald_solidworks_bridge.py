"""
ald_solidworks_bridge.py — REMOVED

The SolidWorks CLI bridge (invoked by the C# addin via subprocess) has been
removed from this project.  This stub is kept so that legacy subprocess calls
exit with a clear error message instead of a Python traceback.
"""
import sys

print(
    "ERROR: ald_solidworks_bridge.py has been removed.  "
    "SolidWorks CLI integration is no longer supported.",
    file=sys.stderr,
)
sys.exit(1)
