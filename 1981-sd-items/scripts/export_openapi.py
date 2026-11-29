"""导出 OpenAPI 片段（交付物之一）。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sd.main import app

out = os.path.join(ROOT, "docs", "openapi.json")
spec = app.openapi()
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as fh:
    json.dump(spec, fh, ensure_ascii=False, indent=2, sort_keys=True)
print("written %s paths=%d schemas=%d" % (out, len(spec["paths"]), len(spec["components"]["schemas"])))
