# 07_PUBLISH_STEPS.md — Publishing `REPO_SNAPSHOT/` to GitHub

`REPO_SNAPSHOT/` was extracted cleanly from git tag `paper-freeze-v4` (`82b5128c4ca513a5200ecda099cf8b9d95c17a18`) using `git archive` — it contains **no git history** and **no other branches**.

---

## 1. Choose a License First
No license file was added automatically. Before pushing, pick one of the options below (see `REPO_SNAPSHOT/LICENSE_OPTIONS.md`):
- **MIT License** (permissive; allows reuse with attribution)
- **Apache-2.0 License** (permissive + explicit patent grant — note the published Indian Patent App. `202641126132 A`)
- **BSD 3-Clause License** (permissive, no endorsement clause)
- **All Rights Reserved / Academic Evaluation Only** (if you want reviewers/readers to inspect and reproduce without granting commercial redistribution rights)

---

## 2. Exact Commands to Create & Push the New GitHub Repository

1. Create a **new, empty** repository on GitHub (e.g., `phoenix-self-healing-nqcomp2027`) **without** initializing a README or `.gitignore`.
2. Run the following commands in PowerShell from `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\REPO_SNAPSHOT`:

```powershell
cd D:\PROJECTS\Major\NQCOMP2027_756_FINAL\REPO_SNAPSHOT

# Initialize a fresh single-commit repository (no prior history)
git init -b main

# Add your chosen LICENSE file first if desired, then stage all snapshot files
git add .
git commit -m "chore: public artifact snapshot for NQCOMP 2027 paper 756 (paper-freeze-v4)"

# Link to your new GitHub repository and push
git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO_NAME>.git
git push -u origin main
```

3. After pushing, copy the repository URL and insert it into `01_paper/main.tex` using the template in `01_paper/REPO_LINK_SENTENCE.md`.
