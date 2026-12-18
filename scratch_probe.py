import importlib.util, re
from pathlib import Path
root = Path(importlib.util.find_spec("unsloth").origin).parent
for p in root.rglob("*.py"):
    rel = str(p.relative_to(root))
    if rel == "save.py":
        continue
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        continue
    if "adapter_config.json" in txt:
        print("====", rel)
        for i, line in enumerate(txt.splitlines(), 1):
            if "adapter_config.json" in line or "adapter" in line.lower() and "from_pretrained" in line:
                print(i, line[:180])
