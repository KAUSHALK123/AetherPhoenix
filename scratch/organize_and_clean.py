import shutil
import os

root = r"d:\PROJECTS\Major"

# 1. paper_yesterday_text_edits
yesterday_dir = os.path.join(root, "paper_yesterday_text_edits")
old_camera_dir = os.path.join(root, "CAMERA DRAFT FINAL PAPER")

if os.path.exists(old_camera_dir):
    if os.path.exists(yesterday_dir):
        shutil.rmtree(yesterday_dir)
    shutil.move(old_camera_dir, yesterday_dir)
    print("Moved 'CAMERA DRAFT FINAL PAPER' to 'paper_yesterday_text_edits'")
elif not os.path.exists(yesterday_dir):
    os.makedirs(yesterday_dir, exist_ok=True)
    print("Created 'paper_yesterday_text_edits'")

# 2. paper_today_empirical_final
today_dir = os.path.join(root, "paper_today_empirical_final")
os.makedirs(today_dir, exist_ok=True)

today_files = [
    "main.pdf",
    "main.tex",
    "main_highlighted.pdf",
    "main_highlighted.tex",
    "main_before_experiments.tex",
    "CHANGES.md",
    "QUESTIONS.md",
]

for fname in today_files:
    src = os.path.join(root, fname)
    if os.path.exists(src):
        dst = os.path.join(today_dir, fname)
        shutil.copy2(src, dst)
        print(f"Copied {fname} to paper_today_empirical_final")

# Copy extracted_figures to today_dir if not present
fig_src = os.path.join(root, "extracted_figures")
fig_dst = os.path.join(today_dir, "extracted_figures")
if os.path.exists(fig_src):
    if os.path.exists(fig_dst):
        shutil.rmtree(fig_dst)
    shutil.copytree(fig_src, fig_dst)
    print("Copied extracted_figures to paper_today_empirical_final")

# 3. Remove test files
files_to_remove = [
    os.path.join(root, "test_bad.pptx"),
    os.path.join(root, "test_bad2.pptx"),
    os.path.join(root, "test_notes.pptx"),
    os.path.join(root, "health_check.pdf"),
    os.path.join(root, "health_check_content.md"),
    os.path.join(root, "health_check_doc.md"),
    os.path.join(root, "pdf_extracted_text.txt"),
    os.path.join(root, "backend", "artifacts", "test_meta.txt"),
]

for fpath in files_to_remove:
    if os.path.exists(fpath):
        os.remove(fpath)
        print(f"Removed test file: {os.path.basename(fpath)}")

print("All organization and cleanup tasks completed successfully!")
