# Employee Policy Assistant — RAG + Playwright + Streamlit

## Architecture

Employee
  ↓
Streamlit UI
  ↓
Python RAG service
  ├── ChromaDB vector store
  ├── LLM (OpenAI-compatible API)
  └── Playwright PMS connector
          ↓
    Internal PMS Policy Portal

## Features

- Login to an internal PMS portal with Playwright.
- Extract policy page text after authentication.
- Chunk and index content in persistent ChromaDB.
- Retrieve relevant policy chunks for employee questions.
- Generate grounded answers using an OpenAI-compatible LLM.
- Display source policy titles.
- Credentials are loaded from `.env`, never hard-coded.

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

### 3. Configure credentials

```bash
cp .env.example .env
```

Edit `.env`:

```env
PMS_USERNAME=your_username
PMS_PASSWORD=your_password
LLM_API_KEY=your_api_key
```

Never commit `.env` to Git.

### 4. Start

```bash
streamlit run app.py
```

Then open the local Streamlit URL.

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

- Store secrets in environment variables or a secret manager.
- Use HTTPS.
- Use SSO/OIDC where available.
- Restrict PMS automation to approved routes.
- Never expose PMS passwords in logs.
- Validate that retrieved documents belong to the requesting employee/tenant.
# PMS_Agent
