"""Validate source and create an Enigma2 installation ZIP (stdlib only)."""
import ast
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "HazenaTV"

def main():
    version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    if not version or any(c not in "0123456789." for c in version):
        raise ValueError("Invalid version")
    sources = sorted(PLUGIN.glob("*.py"))
    for path in sources:
        source = path.read_text(encoding="utf-8-sig")
        compile(source, str(path), "exec")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "skin" for t in node.targets):
                ET.fromstring(ast.literal_eval(node.value))
    png = PLUGIN / "coffee-qr.png"
    if not png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Missing or invalid QR PNG")
    output = ROOT / "dist" / ("HazenaTV-Octagon-v%s.zip" % version)
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in sources + [png]:
            archive.write(path, path.relative_to(ROOT).as_posix())
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("Invalid ZIP")
    print("Validated Python, screen XML and PNG; created %s" % output.name)

if __name__ == "__main__":
    main()
