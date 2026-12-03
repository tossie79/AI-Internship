# AI Engineering Bootcamp v2: Week 1 setup notes

Reference for redoing or extending the Week 1 `/ask` assignment.

- Local clone: `~/dev/tosin/ai-engineering-bootcamp/AI-Internship`
- Project folder: `AI-Internship/ai-engineering-bootcamp-v2/week-1`
- Fork: https://github.com/tossie79/AI-Internship
- Upstream (instructor): https://github.com/akshika47/AI-Internship
- Live API: https://<your-service>.onrender.com (keep private: no auth, it spends your OpenAI credit)

---

## 1. Local Python environment

The venv lives **inside `week-1/`**, because `test_all_stages.py` hardcodes `week-1/.venv/bin/uvicorn`.

```bash
cd ~/dev/tosin/ai-engineering-bootcamp/AI-Internship/ai-engineering-bootcamp-v2/week-1

deactivate 2>/dev/null                                   # leave any other project's venv first
~/.pyenv/versions/3.12.12/bin/python3.12 -m venv .venv   # build from pyenv, not from an active venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
cp .env.example .env                                     # then set OPENAI_API_KEY=sk-...
```

Check that git ignores the secrets:

```bash
git check-ignore -v .env .venv     # should print the .gitignore rule for each
git status --short .env            # should print nothing
```

---

## 2. Running locally

```bash
source .venv/bin/activate

# API (full system = stage 5)
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
# or one stage: uvicorn serve_stage1:app --host 127.0.0.1 --port 8000 --reload

# Test
curl -s -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is RAG?", "model": "gpt-4o-mini"}'

# Swagger UI: http://127.0.0.1:8000/docs
# Note: GET / returns {"detail":"Not Found"}. That is expected, only POST /ask exists.

# Streamlit UI (second terminal)
streamlit run demo_page.py         # set "API base URL" in the sidebar

# Smoke test all 5 stages (makes real OpenAI calls, small cost)
python test_all_stages.py
```

Tip: send `"model": "gpt-4o-mini"`. The default `gpt-4o` costs roughly 17x more.

---

## 3. GitHub fork

1. Forked `akshika47/AI-Internship` to `tossie79/AI-Internship` (kept the original name, "main branch only" ticked).
2. Installed the Render GitHub app with **Only select repositories → AI-Internship** (not all repos, since it asks for write access).

---

## 4. Render deployment

New → **Web Service** → Git Provider → `tossie79/AI-Internship`

| Field | Value |
|---|---|
| Name | `<your-service>` (becomes the URL) |
| Language | Python 3 |
| Branch | `main` |
| Region | Frankfurt (EU Central) or any |
| Root Directory | `ai-engineering-bootcamp-v2/week-1` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Instance Type | Free |
| Health Check Path (Advanced) | `/docs` |

Environment variables:

| Key | Value |
|---|---|
| `OPENAI_API_KEY` | your key (never use "Generate") |
| `PYTHON_VERSION` | `3.12.12` |

Gotchas:
- Render pre-fills `gunicorn your_application.wsgi`. Replace it, or the deploy fails.
- Without Root Directory, the build cannot find `requirements.txt`.
- `--host 0.0.0.0 --port $PORT` is required on Render (127.0.0.1:8000 only works locally).
- Free tier sleeps after ~15 min idle. The first request after that takes 30 to 60 s.
- To stop spending: Render → service → Settings → Suspend Web Service.

Verify:

```bash
curl -s -X POST https://<your-service>.onrender.com/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is RAG in one sentence?", "model": "gpt-4o-mini"}'
```

---

## 5. Git: personal GitHub account over SSH

### Why

This Mac's default GitHub login (Keychain and `gh`) is the **work** account `<work-account>`.
Pushing to personal repos with it fails with `403 ... denied to <work-account>`.
HTTPS also rejects passwords ("Password authentication is not supported").

Chosen fix: a **separate SSH key for the personal account `tossie79`, one key per laptop**,
reached through an SSH alias `github-personal`. Work repos keep using HTTPS as
`<work-account>` and are not affected. No token needed.

### 5.1 Setup on this laptop (work Mac)

**a. SSH alias** in `~/.ssh/config` (folder `chmod 700`, file `chmod 600`):

```
# Personal GitHub account (tossie79). Use: git@github-personal:tossie79/<repo>.git
# Work repos are unaffected (they use HTTPS as <work-account>).
Host github-personal
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519_tossie79
  IdentitiesOnly yes
  AddKeysToAgent yes
  UseKeychain yes
```

`IdentitiesOnly yes` makes SSH offer only this key, so GitHub always sees `tossie79`.
`UseKeychain yes` stores the passphrase in macOS Keychain so you type it once.

**b. Generate the key** (with a passphrase) and load it into Keychain:

```bash
ssh-keygen -t ed25519 -C "tossie79 work-mac" -f ~/.ssh/id_ed25519_tossie79
ssh-add --apple-use-keychain ~/.ssh/id_ed25519_tossie79
```

**c. Add the public key to GitHub** (logged in as **tossie79**):

```bash
pbcopy < ~/.ssh/id_ed25519_tossie79.pub     # copies the PUBLIC key (.pub) only
```

GitHub → Settings → SSH and GPG keys → New SSH key → Title `work-mac`, Key type
`Authentication Key`, paste, Add.

Never share or copy the private key (the file without `.pub`).

**d. Test:**

```bash
ssh -T git@github-personal
# expected: Hi tossie79! You've successfully authenticated, but GitHub does not provide shell access.
```

**e. Point the fork at the alias:**

```bash
cd ~/dev/tosin/ai-engineering-bootcamp/AI-Internship
git remote rename origin upstream            # only if origin still points at akshika47
git remote add origin git@github-personal:tossie79/AI-Internship.git
# or, if origin already exists:
git remote set-url origin git@github-personal:tossie79/AI-Internship.git
git remote -v
```

Result:

```
origin    git@github-personal:tossie79/AI-Internship.git   (your fork, push here)
upstream  https://github.com/akshika47/AI-Internship.git    (instructor, pull new weeks)
```

### 5.2 Day-to-day

`main` tracks **your fork** (`origin`), and pushing to the instructor's repo is blocked:

```bash
git branch -u origin/main main                                          # main tracks the fork
git remote set-url --push upstream DISABLED-do-not-push-to-instructor   # upstream is fetch-only
```

```
origin    git@github-personal:tossie79/AI-Internship.git   (fetch + push)
upstream  https://github.com/akshika47/AI-Internship.git    (fetch only; push is DISABLED)
```

```bash
git push                   # = git push origin main  -> your fork; Render auto-redeploys
git pull                   # = git pull origin main  -> your fork (e.g. changes made on laptop 2)
git pull upstream main     # get new weeks from the instructor, then `git push` to copy them to your fork
```

Undo the push block: `git remote set-url --push upstream https://github.com/akshika47/AI-Internship.git`

New personal repos (e.g. the capstone): create on github.com, then clone with the alias:

```bash
git clone git@github-personal:tossie79/<repo>.git
```

If a repo was cloned with a plain `github.com` URL, fix it with:

```bash
git remote set-url origin git@github-personal:tossie79/<repo>.git
```

Working across two laptops: code moves through GitHub. `git pull` before you start,
`git push` when you stop.

### 5.2b Commit identity (author email)

SSH decides who may push; `user.email` decides the author shown on commits. The global
email on this Mac is the work address, so personal folders override it:

`~/.gitconfig` (appended):

```ini
# Personal projects (tossie79): use personal email for commits
[includeIf "gitdir:~/dev/tosin/"]
	path = ~/.gitconfig-personal
```

`~/.gitconfig-personal`:

```ini
[user]
	email = 12432348+tossie79@users.noreply.github.com
```

Any repo under `~/dev/tosin/` (AI-Internship, the capstone, ...) commits as the GitHub noreply email (keeps the real address private);
everything else keeps the work email. Check inside a repo with `git config user.email`.
Commit emails are public on GitHub, hence the noreply address (GitHub → Settings → Emails,
with "Keep my email addresses private" on). GitHub still links these commits to tossie79.
Change it with: `git config --file ~/.gitconfig-personal user.email "<address>"`

### 5.3 Setup on laptop 2

Each laptop gets **its own** key. Do not copy keys between machines.

```bash
ssh-keygen -t ed25519 -C "tossie79 laptop-2" -f ~/.ssh/id_ed25519_tossie79
ssh-add --apple-use-keychain ~/.ssh/id_ed25519_tossie79     # macOS only
pbcopy < ~/.ssh/id_ed25519_tossie79.pub                      # macOS; else: cat the .pub file
```

Add it on GitHub (as tossie79) with a different title, e.g. `laptop-2`.

- **Laptop 2 also has a work GitHub account:** add the same `github-personal` block to
  `~/.ssh/config` and use `git@github-personal:tossie79/<repo>.git` URLs.
- **Laptop 2 is personal only:** you can skip the alias. Point SSH at the key with
  `Host github.com` + `IdentityFile ~/.ssh/id_ed25519_tossie79`, and use normal
  `git@github.com:tossie79/<repo>.git` URLs.

Test with `ssh -T git@github-personal` (or `ssh -T git@github.com`).

### 5.3b Setup on the Windows laptop

Use **PowerShell**. Windows 10/11 include OpenSSH; Git for Windows is needed for git.

**a. Start the SSH agent once** (PowerShell **as Administrator**):

```powershell
Get-Service ssh-agent | Set-Service -StartupType Automatic
Start-Service ssh-agent
```

**b. Generate the key and load it** (normal PowerShell; set a passphrase when asked):

```powershell
ssh-keygen -t ed25519 -C "tossie79 windows" -f $HOME\.ssh\id_ed25519_tossie79
ssh-add $HOME\.ssh\id_ed25519_tossie79
Get-Content $HOME\.ssh\id_ed25519_tossie79.pub | Set-Clipboard     # copy PUBLIC key
```

Add it on GitHub (as tossie79): Settings → SSH and GPG keys → New SSH key, title `windows`.

**c. SSH config** at `C:\Users\<you>\.ssh\config` (no file extension):

- **Personal-only laptop** (simplest, use normal GitHub URLs):
  ```
  Host github.com
    User git
    IdentityFile ~/.ssh/id_ed25519_tossie79
    IdentitiesOnly yes
  ```
  Clone with `git@github.com:tossie79/<repo>.git`.
- **Laptop also has a work GitHub account**: use the `github-personal` block from 5.1
  **without** the `UseKeychain yes` line (macOS only; Windows SSH rejects it), and clone
  with `git@github-personal:tossie79/<repo>.git`.

**d. Make Git use Windows OpenSSH** (so it shares the agent from step a):

```powershell
git config --global core.sshCommand "C:/Windows/System32/OpenSSH/ssh.exe"
```

**e. Test and clone:**

```powershell
ssh -T git@github.com          # or: ssh -T git@github-personal
# expected: Hi tossie79! ...
cd $HOME\dev
git clone git@github.com:tossie79/AI-Internship.git
cd AI-Internship
git remote add upstream https://github.com/akshika47/AI-Internship.git
git remote set-url --push upstream DISABLED-do-not-push-to-instructor
```

**f. Commit identity:**

```powershell
git config --global user.name "Tosin"
git config --global user.email "12432348+tossie79@users.noreply.github.com"
```

(On a personal-only laptop the global setting is enough; no `includeIf` needed.)

**g. Python project on Windows:**

```powershell
cd ai-engineering-bootcamp-v2\week-1
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
Copy-Item .env.example .env       # then add OPENAI_API_KEY
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Notes: `test_all_stages.py` hardcodes `.venv/bin/uvicorn`, which does not exist on Windows
(it is `.venv\Scripts\uvicorn.exe`), so the smoke test will not start servers there as-is.
`curl` in PowerShell can be an alias; use `curl.exe` with the same arguments.

**Removing it later:** delete the `windows` key on GitHub, then
`Remove-Item $HOME\.ssh\id_ed25519_tossie79*` and remove the block from `.ssh\config`.

### 5.4 Removing it (e.g. before returning this laptop)

Do these in order.

1. **Push everything** so nothing exists only on this laptop:
   ```bash
   cd <each personal repo>
   git status                  # should be clean
   git push origin main
   ```
2. **Revoke on GitHub** (as tossie79, from any device): Settings → SSH and GPG keys →
   delete `work-mac`. Also delete any personal access tokens made on this laptop
   (Settings → Developer settings → Fine-grained tokens). From this point the laptop
   cannot reach the account even if files are recovered. Laptop 2 keeps working.
3. **Delete the key and alias locally:**
   ```bash
   ssh-add -d ~/.ssh/id_ed25519_tossie79 2>/dev/null       # unload from agent
   rm ~/.ssh/id_ed25519_tossie79 ~/.ssh/id_ed25519_tossie79.pub
   # remove the "Host github-personal" block from ~/.ssh/config
   # (this config only holds that block, so you can delete the file:)
   rm ~/.ssh/config
   ```
   Then open **Keychain Access**, search `id_ed25519_tossie79`, and delete the saved passphrase.
4. **Remove any HTTPS login saved for tossie79** (from the earlier token attempt):
   ```bash
   printf 'protocol=https\nhost=github.com\nusername=tossie79\n\n' | git credential-osxkeychain erase
   ```
5. **Delete personal code and secrets:**
   ```bash
   rm -rf ~/dev/tosin           # personal clones, including .env files with the OpenAI key
   ```
6. **Rotate the OpenAI key** (it lived in `.env` here): platform.openai.com → API keys →
   create a new key, update it in Render (service → Environment → `OPENAI_API_KEY`),
   then delete the old key.
7. **Remove the personal commit identity:** delete the `includeIf "gitdir:~/dev/tosin/"`
   block from `~/.gitconfig`, then `rm ~/.gitconfig-personal`.
8. **Sign out in the browser** of GitHub (tossie79), Render and OpenAI.

To remove only the SSH setup but keep using the laptop, do steps 2 and 3.

---

## 6. Assignment checklist (basic submission)

- [x] Fork or clone the Week 1 starter repo
- [x] Run locally with OpenAI key in `.env`; `.env` is git-ignored
- [x] Deploy to Render with `OPENAI_API_KEY` in Render env vars
- [x] Live `/ask` returns `answer`, `tokens_used`, `cost_usd`
- [x] Streamlit UI calling the live `/ask`, screenshotted (Demo 5 tab)
- [ ] Submit `https://<your-service>.onrender.com` on the assignment page (not publicly)

---

## 7. Known limitations in the starter code (possible extensions)

1. Retry only catches validation errors. OpenAI errors (bad key, rate limit, timeout) become a raw 500. Catch `openai.APIError` and return 502/503.
2. Cost and latency count only the successful attempt, so `force_bad` retries understate real cost.
3. Unknown model names are silently priced at `gpt-4o` rates; prices are hardcoded.
4. `model` accepts any string. Restrict it with `Literal["gpt-4o", "gpt-4o-mini", "o3-mini"]`.
5. The live endpoint has no auth. Add an API key header check before sharing the URL.
