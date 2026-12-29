# SubSentinel

**Local-first subscription discovery and human-reviewed cancellation assistant.** Import recurring transaction evidence, extract candidate subscriptions from authorized receipts, deduplicate records, review monthly burn rates and navigate curated vendor cancellation playbooks.

> Educational MVP: no live cancellation, automatic messaging, account login, bank connection, or password-store access. A canceled status is a user-reported observation, not provider confirmation. Demo records are fictional.

## Architecture

```text
Read-only Gmail / IMAP   Bank CSV   Subscription-export JSON
           |                 |                |
   redacted local LLM    recurrence       field allowlist
      extraction         heuristic         validation
           +-----------------+----------------+
                  SQLModel entity dedup
                     SQLite + evidence
                         FastAPI
                  React / TypeScript dashboard
                     Human-reviewed playbook
```

## Repository layout

```text
subsentinel/
├── backend.py        # validated API routes, KPIs, reviewed status
├── schema.py         # SQLModel subscriptions/evidence and deduplication
├── ingest.py         # bank/browser import, redaction, structured local LLM
├── connectors.py     # Gmail read-only & IMAP BODY.PEEK
├── assist.py         # opt-in isolated Playwright account-page assist
├── test_backend.py   # pytest checks
├── App.tsx           # dashboard and review workflow
├── main.tsx / style.css / index.html
├── package.json / tsconfig.json / vite.config.ts
└── requirements.txt / .gitignore
```

## Local development

Requires Python 3.10+ and a Node.js version supported by Vite 6. In two terminals:

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend:app --host 127.0.0.1 --port 8011
```

```bash
npm install
npm run dev
```

Open the URL emitted by Vite (usually http://127.0.0.1:5173). API documentation: http://127.0.0.1:8011/docs. `npm run build` checks TypeScript and builds the frontend.

## Input formats

Bank/card CSV (positive debit amount; same merchant/amount repeated at weekly/monthly/annual intervals is a **candidate**, not proof):
```csv
vendor,date,amount,currency
Example Service,2026-01-01,9.99,USD
Example Service,2026-02-01,9.99,USD
```

Browser-export JSON means **subscription records only**, not browser profile databases or login/password exports:
```json
[{"vendor":"Spotify","plan_name":"Premium","billing_cycle":"monthly","amount":"10.99","currency":"USD","status":"candidate","confidence_score":0.6}]
```

The schema includes vendor, plan name, billing cycle, amount, currency, next renewal and trial dates, status, heuristic confidence, and a curated cancellation URL. Only documented input fields are read. Unknown plans dedup conservatively by normalized vendor, cycle, currency and amount; distinct plans retain separate keys. Evidence fingerprints prevent repeat imports. The DB stores structured records, not raw bank statements or emails.

## Optional live discovery (off by default)

1. For Gmail, obtain a user-authorized OAuth access token scoped to [gmail.readonly](https://developers.google.com/workspace/gmail/api/auth/scopes), and supply it in the process environment as SUBSENTINEL_GMAIL_TOKEN. This example does not implement automated OAuth consent/token refresh.
2. Alternatively set SUBSENTINEL_IMAP_HOST, SUBSENTINEL_IMAP_USER and SUBSENTINEL_IMAP_APP_PASSWORD. IMAP selects the mailbox read-only and fetches with BODY.PEEK.
3. Run a local Ollama server with an installed compatible model; set SUBSENTINEL_OLLAMA_MODEL to that model name. Structured extraction uses a JSON schema through localhost, after best-effort pattern redaction.
4. Explicitly authorize email discovery in the dashboard. The connector caps retrieval, filters relevant subjects and records candidates for review.

Never paste credentials in Git, issue comments or the dashboard. Local LLM redaction is heuristic, not a guarantee; keep your local model and permissions appropriately configured. Gmail/IMAP/LLM integrations require real user configuration and have not been live-account tested.

## Human-in-the-loop Playwright assist

```bash
python -m playwright install chromium
python assist.py spotify
```

The CLI asks permission before opening a curated official account page, uses a fresh browser context, and lets you sign in and review cancellation terms manually. It does not read passwords, click cancellation controls, or retain session state. Do not interpret annualized cost or canceled spend as guaranteed savings/refunds.

## API

- GET /demo — fictional dataset (preview without persisting)
- GET /api/subscriptions, /api/kpis, /api/playbooks
- POST /api/import — bank/browser/manual structured records
- POST /api/email — explicitly approved Gmail/IMAP and local extraction
- POST /api/subscriptions/{id}/review — explicit user-reported status review

## Tests and next steps

`python -m pytest -q`. Tests cover deduplication, recurrence, redaction, field constraints and curated links. The project uses local SQLite; set SUBSENTINEL_DB_URL if needed. Production work includes secure OAuth lifecycle, more robust identity resolution, multi-account support, provider-specific terms validation, encrypted storage, access control and approved provider integrations. The app is built to run on localhost, not on an unauthenticated public host.

--- Verified locally: 8 pytest tests passed; TypeScript check and Vite production build completed. External live integrations remain opt-in and unverified.
