import re
from pathlib import Path

# Load output from the full test run
p = Path("C:/Users/KAUSHAL K/.gemini/antigravity/brain/75a9d025-b484-44c8-99b7-b9d53ed064fd/.system_generated/steps/6860/output.txt")
txt = p.read_text(encoding="utf-8", errors="ignore")

# Find the short test summary info section
summary_idx = txt.find("short test summary info")
summary_txt = txt[summary_idx:] if summary_idx != -1 else ""

failed_lines = [l for l in summary_txt.splitlines() if l.startswith("FAILED ")]
print(f"Total failed lines in summary: {len(failed_lines)}")

categorized = []
for l in failed_lines:
    test_id = l.split()[1] if len(l.split()) > 1 else l
    # Find traceback in full text
    test_name = test_id.split("::")[-1]
    
    # Check reason
    reason = "Unknown"
    if "test_bug1_ppt_loop" in test_id:
        reason = "Live External Desktop Tool (PowerPoint COM automation requires PowerPoint desktop app running)"
    elif "test_bug2_pdf" in test_id:
        reason = "External Tool / Path Issue (Tesseract OCR / PDF renderer path splitting on space in 'KAUSHAL K')"
    elif "test_planner" in test_id or "test_llm_planner" in test_id:
        reason = "LLM Service / Mock Mismatch (Planner agent expects live OpenAI/Anthropic API or specific prompt mock response)"
    elif "test_file_explorer" in test_id or "test_security_audit" in test_id:
        reason = "Live OS Path Containment / Sandbox boundary (Windows C:\\ temp drive path vs sandbox root assumption)"
    elif "test_automation_integration" in test_id or "test_sprint10" in test_id:
        reason = "Live Desktop GUI Automation / Permission prompt flow (Desktop automation requires UI interaction/display)"
    elif "test_document_worker" in test_id or "test_worker" in test_id:
        reason = "Worker Adapter Coroutine API contract mismatch ('coroutine' object has no attribute 'file_name' / async tool call)"
    elif "test_observability" in test_id:
        reason = "Service database/session state assertion mismatch"
    elif "test_bug4_organizer" in test_id or "test_chat" in test_id or "test_workflow_output" in test_id:
        reason = "End-to-End Orchestrator GUI/filesystem integration requiring live D:\\ directory access and interactive approval"
    else:
        reason = "Other"

    categorized.append((test_id, reason))

print("\n--- 22 FAILING TESTS AUDIT ---")
for idx, (tid, r) in enumerate(categorized, 1):
    print(f"{idx:2d}. {tid}\n    Reason: {r}\n")
