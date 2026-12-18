import subprocess, time, re, json
from pathlib import Path
log = Path("/content/MedAi/logs/train_generalist.log")
time.sleep(480)
txt = log.read_text(encoding="utf-8", errors="replace")
lines = [l for l in txt.splitlines() if l.strip()]
print("LOG_LEN", len(txt))
print("\n".join(lines[-14:])[-2600:])
print("GPU", subprocess.run("nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader", shell=True, capture_output=True, text=True).stdout.strip())
print("STILL", bool(subprocess.run("pgrep -f 'train_stage.py --name generalist'", shell=True, capture_output=True, text=True).stdout.strip()))
mir = Path("/content/drive/MyDrive/MedAi/checkpoints/generalist")
print("MIRROR", sorted(p.name for p in mir.iterdir()) if mir.exists() else None)
ck = Path("/content/MedAi/outputs/generalist")
print("CKPT", sorted(p.name for p in ck.iterdir()) if ck.exists() else None)
