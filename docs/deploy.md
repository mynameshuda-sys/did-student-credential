# Deploying the public demo (a link anyone can open)

**In plain language:** the hosted demo is one small server on Render (a hosting service with a free tier). Inside it runs a **private** test blockchain that nobody else can reach, plus the web app in **public demo mode**. Visitors open the link and can do the whole demo: create a wallet, issue a credential to themselves, claim it, present it, revoke it. They need no passwords. Every time the server restarts, it starts a fresh, empty demo.

## What public demo mode changes

| | Local mode (`dev-up.ps1`) | Public demo (`serve_public.py`, Docker) |
| --- | --- | --- |
| Blockchain | Hardhat node on your PC | Private Hardhat node inside the server, on 127.0.0.1 only |
| Keys | Hardhat local accounts #0/#1 in `backend/.env` | Fresh random keys made at start-up, kept in memory only |
| Admin page | Register / deactivate with the admin token | Read-only. Changes are turned off so visitors can't break the shared demo |
| Issuer page | Needs the issuer token; shows all credentials | No token. Each browser sees and revokes only the credentials it issued |
| Limits | None | Per-connection rate limits (e.g. 10 issues per 10 minutes) |
| Banner | "Prototype on a local test chain" | "Public demo… never enter real names or student numbers" |
| Web server | Flask development server on 127.0.0.1:5000 | `waitress` on 0.0.0.0:$PORT behind Render's HTTPS |
| Data | Kept until you restart the chain | Lost on every restart, sleep or redeploy (fresh demo) |

Verification works exactly the same in both modes. Tested: `backend/tests/test_public_demo.py` (7 tests), and the full 10-step browser demo against `scripts/serve_public.py` run locally (`docs/evidence/public-demo/`).

## Render free tier, as documented (checked 2026-12-02)

- A free web service has 0.1 CPU and 512 MB RAM. Source: https://render.com/docs/blueprint-spec
- It "spins down" after 15 minutes without traffic. The next visit wakes it in about one minute. Source: https://render.com/docs/free
- 750 free instance hours per month per workspace. Source: https://render.com/docs/free
- The filesystem is ephemeral: everything is lost on redeploy, restart or spin-down. For this demo that is intended. Source: https://render.com/docs/free
- The app must listen on `0.0.0.0` at the `PORT` variable (default `10000`). Source: https://render.com/docs/web-services
- A public Git repository can be deployed by URL without connecting a GitHub account, but then pushes do not redeploy automatically. Source: https://render.com/docs/web-services

⚠ Not tested here: Docker is not installed on the build PC, so the container itself was not built locally. The same start-up script (`scripts/serve_public.py`) was run and tested on Windows. If the Render build fails, open the build log and send me the error.

## Step 1: put the code on GitHub

1. Sign in at https://github.com and click **New repository**.
   - Name: `did-student-credential` (any name works).
   - **Public** lets Render deploy it without linking accounts. **Private** works too, but you then connect GitHub to Render (step 2, option A).
   - Do **not** tick "Add a README" (the project already has one).
2. In PowerShell, in the project folder (replace `YOUR-NAME`):
   ```powershell
   git remote add origin https://github.com/YOUR-NAME/did-student-credential.git
   git push -u origin main
   ```
   Git opens a browser window to sign in the first time.

⚠ A public repository shows the name and email address stored in every commit. If you don't want your email public, make the repository private and use option A below.

What gets uploaded: the code, docs and evidence screenshots/videos. `backend/.env`, `.venv`, `node_modules`, the guide `.docx` and local databases are git-ignored and are **not** uploaded. A secret scan of the full history passed (`docs/evidence/secret-scan.txt`).

## Step 2: create the service on Render

Sign up at https://render.com (free). Then choose one option.

**Option A: Blueprint (GitHub connected; redeploys automatically on every push)**
1. In the Render dashboard click **New → Blueprint**.
2. Connect your GitHub account when asked and pick the repository.
3. Render reads `render.yaml` (one free Docker web service, health check `/api/health`). Click **Apply**.

**Option B: public repository URL (no GitHub connection)**
1. Click **New → Web Service**, then the **Public Git Repository** tab.
2. Paste `https://github.com/YOUR-NAME/did-student-credential` and click **Connect**.
3. Set **Language: Docker** and **Instance type: Free**.
4. Under Advanced, set **Health Check Path** to `/api/health`. `PUBLIC_DEMO=1` is already set in the Dockerfile.
5. Click **Create Web Service**.

The first build installs Node and Python packages and compiles the contract, so it takes a few minutes. When the log shows `serving the public demo` and the status is **Live**, your link is at the top of the page, for example `https://did-student-credential-demo.onrender.com`.

## Step 3: check the link

Open the link and check that the yellow **Public demo** banner shows. Then run the automated demo against it:

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py --base https://YOUR-SERVICE.onrender.com --out docs/evidence/hosted-demo
```

## Step 4: share it

Send the link. Tell testers:
- The first visit after a quiet spell can take about a minute while the server wakes up.
- They should follow the steps on the home page: Wallet → Issuer → Wallet → Verifier → Wallet → Verifier.
- Data resets when the server restarts. Old credentials in a wallet are then marked "from an earlier demo run"; claim a new one.
- Use made-up data only.

## Updating or turning it off

- **Update:** push to GitHub. Option A redeploys automatically. With option B, click **Manual Deploy** in Render.
- **Turn off:** in Render, open the service → **Settings** → **Suspend** or **Delete**.
