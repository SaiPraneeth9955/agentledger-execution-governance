from pathlib import Path
import hashlib

manifest = Path("evidence/manifest.sha256")
files = sorted(
    [
        *Path("evidence").glob("*"),
        *Path("docs/screenshots").glob("*.png"),
        *Path("docs/demo").glob("*"),
    ]
)
lines = [
    hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.as_posix()
    for f in files
    if f.is_file() and f != manifest
]
manifest.write_text("\n".join(lines) + "\n", encoding="utf8")
