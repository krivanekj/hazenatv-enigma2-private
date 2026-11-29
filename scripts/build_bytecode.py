"""Create a sourceless installation ZIP for the receiver's Python 3.13."""
from pathlib import Path
import sys
import py_compile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
if sys.version_info[:2] != (3, 13):
    raise SystemExit("Use CPython 3.13, matching the receiver")
version = (ROOT / "VERSION").read_text().strip()
target = ROOT / "build" / "bytecode" / "HazenaTV"
target.mkdir(parents=True, exist_ok=True)
for name in ("__init__", "plugin"):
    py_compile.compile(str(ROOT / "HazenaTV" / (name + ".py")),
        cfile=str(target / (name + ".pyc")), dfile="HazenaTV/" + name + ".py", doraise=True)
output = ROOT / "dist" / ("HazenaTV-v%s-python313-bytecode.zip" % version)
output.parent.mkdir(exist_ok=True)
with ZipFile(output, "w", ZIP_DEFLATED) as archive:
    for path in sorted(target.glob("*.pyc")):
        archive.write(path, "HazenaTV/" + path.name)
    archive.write(ROOT / "HazenaTV" / "coffee-qr.png", "HazenaTV/coffee-qr.png")
print(output)
