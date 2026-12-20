"""Generate the browser inputs from the same models and scans as the CLI."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from vjtag.web import PROFILES
from vjtag.runner import run

data = {}
for name, spec in PROFILES.items():
    result, vectors = run(spec)
    if not result["passed"]:
        raise ValueError(result)
    data[name] = dict(spec=spec, vectors=vectors)
(root/"web"/"fixtures.js").write_text("const fixtures = "+json.dumps(data, separators=(',', ':'))+";\n", encoding="utf8")
