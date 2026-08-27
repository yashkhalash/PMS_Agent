# Employee Policy Assistant — RAG + Playwright + Streamlit

## Architecture

Employee
  ↓
Streamlit UI (login → assistant / profile / settings)
  ↓
Python RAG service
  ├── ChromaDB vector store
  ├── LLM (OpenAI-compatible API)
  └── Playwright PMS connector
          ↓
    Internal PMS Policy Portal

## Features

- Custom Nyusoft-style login page is the first screen. PMS username and password are entered there (not stored in `.env`).
- Password field includes a show/hide eye toggle.
- Profile page loads employee fields, photo, and leave balance from PMS after sign-in.
- Settings page stores LLM and vector-store config globally in `data/app_settings.json`.
- After login, extract policy page text, chunk and index it in ChromaDB, and answer from retrieved policy chunks.

## Setup

### 1. Create virtual environment

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### 2. Install packages

```bash
pip install -r requirements.txt
playwright install chromium
```

For Streamlit Community Cloud, also commit `packages.txt` (system libs for Chromium).
The app auto-runs `playwright install chromium` on first startup in the cloud.

### 3. Start

```bash
streamlit run app.py
```

The app opens on the login page. Sign in with your PMS user name and password. Then open **Settings** to save the LLM API key, model, base URL, Chroma path, and collection name. Those values persist in `data/app_settings.json` (this folder is gitignored).

PMS credentials stay in the current session only. "Remember me" stores the user name locally, never the password.

## Important production notes

1. Use an individual employee's PMS credentials or the company's approved service account.
2. Do not use a shared employee credential for all users.
3. Add authentication/authorization before exposing this application to employees.
4. Add tenant/employee access controls if the PMS exposes employee-specific data.
5. Do not index private employee records into a common collection.
6. For policy-only content, consider a dedicated read-only PMS service account.
7. Add audit logging for sync and query operations.
8. Verify your company's authorization to automate the PMS before deploying Playwright.
9. Internal policies may change; schedule periodic synchronization.
10. The included selector logic is a generic adapter. If the PMS login HTML uses custom selectors, update `backend/pms_client.py`.

## Recommended production architecture

Streamlit
  ↓
FastAPI
  ↓
Auth / RBAC
  ↓
RAG Service
  ├── ChromaDB / pgvector
  ├── Embedding model
  └── LLM
  ↓
Playwright Worker
  ↓
PMS

For a larger company deployment, keep Playwright in a worker process rather than running browser automation inside Streamlit requests.

## Security

- Store LLM secrets in the in-app Settings page (or a secret manager), not in git.
- Use HTTPS.
- Use SSO/OIDC where available.
- Restrict PMS automation to approved routes.
- Never expose PMS passwords in logs.
- Validate that retrieved documents belong to the requesting employee/tenant.
# PMS_Agent
