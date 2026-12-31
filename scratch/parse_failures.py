from pathlib import Path
import re

log_path = Path("C:/Users/KAUSHAL K/.gemini/antigravity/brain/75a9d025-b484-44c8-99b7-b9d53ed064fd/.system_generated/steps/6860/output.txt")
txt = log_path.read_text(encoding="utf-8", errors="ignore")

# Find FAILURES section
if "FAILURES" in txt:
    failures_section = txt.split("FAILURES", 1)[1]
    # Split by headers like "___ test_name ___"
    blocks = re.split(r"\n_{3,}\s+([^\n_]+)\s+_{3,}\n", failures_section)
    # blocks[0] is intro, then [name, content, name, content...]
    for i in range(1, len(blocks), 2):
        name = blocks[i].strip()
        body = blocks[i+1]
        e_lines = [line.strip() for line in body.splitlines() if line.startswith("E   ")]
        print(f"FAILED TEST: {name}")
        for el in e_lines[:3]:
            print(f"  {el}")
        print()
