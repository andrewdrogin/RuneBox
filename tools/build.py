"""Build the extension zip and a Blender extension repository index (dist/).

No Blender needed (runs in CI). Same layout as `blender --command extension build`
and `server-generate`, so the dist/ folder can be served as a remote repository.
"""
import hashlib, json, pathlib, sys, tomllib, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC, DIST = ROOT / "runebox", ROOT / "dist"
DIST.mkdir(exist_ok=True)
man = tomllib.loads((SRC / "blender_manifest.toml").read_text(encoding="utf-8"))
zname = f"{man['id']}-{man['version']}.zip"
zpath = DIST / zname
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(SRC.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
            z.write(f, f.relative_to(SRC).as_posix())
data = zpath.read_bytes()
entry = {k: v for k, v in man.items() if k != "build"}
entry.update(archive_url=f"./{zname}", archive_size=len(data),
             archive_hash="sha256:" + hashlib.sha256(data).hexdigest())
index = {"version": "v1", "blocklist": [], "data": [entry]}
(DIST / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
print("built", zpath, len(data), "bytes")
sys.exit(0)
