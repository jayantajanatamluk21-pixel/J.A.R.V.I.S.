# Uploading J.A.R.V.I.S to GitHub

## ⚠️ Read this note first

I checked this project for secrets and sensitive files before writing this
guide. Here's the honest state of things:

- **No hardcoded API keys or tokens found in the code.** Every key (Groq,
  Hugging Face, GitHub, Notion, Telegram, etc.) is loaded from `.env` /
  environment variables — nothing is baked into the Python files.
- **`.env` itself currently has every secret blank** — so it's safe *right
  now*. But the moment you fill it in with real keys to actually run JARVIS,
  it becomes sensitive. A `.gitignore` is included in this project that
  already excludes `.env` (and includes `.env.example`, the safe blank
  template, instead) — don't remove that line.
- **`data/jarvis_memory.db` contains 483 rows of your real conversation
  history** with JARVIS, plus some long-term facts and task memory. This is
  personal data and should never be pushed to GitHub, public or private repo.
  It's excluded by `.gitignore`.
- **`data/KnowledgeVault.db`** holds documents you've personally fed into
  JARVIS's knowledge store (12 documents). Also personal — also excluded.
- **`frontend/files/*.data`** (Responses.data, UserInput.data, Database.data,
  etc.) are live GUI state files and also contain snippets of real
  conversation turns. Excluded.
- **`data/speech_0.mp3` / `speech_1.mp3`** are generated TTS audio from past
  sessions (JARVIS's spoken replies) — excluded, since they can contain
  whatever JARVIS said to you, including sensitive info it read aloud.
- **`data/faces/`, `data/Screenshots/`, `data/Images/`** are currently empty,
  but face-recognition images and screen captures are exactly the kind of
  thing you do **not** want in a public repo later — they're gitignored now
  so they stay out automatically even once JARVIS starts populating them.
- **`__pycache__/`, `.pytest_cache/`** are just build junk — harmless, but
  there's no reason to upload them either. Excluded.

**Bottom line:** as long as you commit from this folder *with the included
`.gitignore` in place*, none of the above will end up on GitHub. The
`.gitignore` already handles it — you don't need to manually delete anything.

If you ever **already** committed a secret before adding `.gitignore`, deleting
the file and committing again is *not* enough — it's still in your Git
history. In that case, rotate (regenerate) the exposed key immediately and
use a tool like [BFG Repo-Cleaner](https://rtyley.github.io/bfg-repo-cleaner/)
or `git filter-repo` to scrub it from history.

---

## One-time setup (do this once per computer)

```powershell
git --version              # confirm Git is installed: https://git-scm.com/downloads
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

---

## Step-by-step: pushing this project to GitHub

1. **Create an empty repo on GitHub first** (don't let GitHub add a README —
   you already have one): go to github.com → New repository → name it → Create.
   Copy the repo URL it gives you, e.g. `https://github.com/you/jarvis.git`.

2. **Initialize Git in this project folder:**
   ```powershell
   cd "J.A.R.V.I.S - Copy"
   git init
   ```

3. **Check what Git is about to track** (do this before your first commit —
   it's your last chance to catch anything the `.gitignore` missed):
   ```powershell
   git status
   ```
   Confirm `.env`, `data/*.db`, `data/*.mp3`, and `frontend/files/*.data` are
   **not** listed. If one of them shows up, double-check `.gitignore` is in
   the folder and spelled correctly.

4. **Stage and make your first commit:**
   ```powershell
   git add .
   git commit -m "Initial commit: J.A.R.V.I.S assistant"
   ```

5. **Connect it to GitHub and push:**
   ```powershell
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   ```

That's it — refresh the GitHub page and your code should be there.

---

## Everyday Git commands you'll use after that

| What you want to do | Command |
|---|---|
| See what changed since your last commit | `git status` |
| See the actual line-by-line changes | `git diff` |
| Stage everything that changed | `git add .` |
| Stage just one file | `git add core/Memory.py` |
| Commit staged changes | `git commit -m "describe what you changed"` |
| Push your commits to GitHub | `git push` |
| Pull down changes (e.g. from another PC) | `git pull` |
| See commit history | `git log --oneline --graph` |
| Create a new branch for an experiment | `git checkout -b feature/new-skill` |
| Switch back to main | `git checkout main` |
| Merge a finished branch into main | `git merge feature/new-skill` |
| Undo changes to a file (not yet committed) | `git restore core/Memory.py` |
| Unstage a file (keep the edits) | `git restore --staged core/Memory.py` |
| See which remote you're pushing to | `git remote -v` |
| Clone this repo onto another PC | `git clone https://github.com/<you>/<repo>.git` |
| Check if a file is actually being ignored | `git check-ignore -v data/jarvis_memory.db` |

### A good habit: commit often, with clear messages

```powershell
git add .
git commit -m "Add smolvlm option for CPU-only vision"
git push
```

Small, frequent commits with a one-line description of *what changed and why*
make it much easier to find and undo a mistake later than one giant
"updated stuff" commit.
