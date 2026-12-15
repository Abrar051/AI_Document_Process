# AI-Powered Document Intelligence

A full-stack application for ingesting business documents, extracting invoice data with an LLM, validating the results, and reviewing or correcting them in a web interface. It was built for the AI Engineer Task 1.3 assignment.

The system accepts PDF, JPG, PNG, TIFF, XLSX, XLS, and CSV files. Digital PDFs and spreadsheets work without an OCR runtime. Scanned documents and images can use the optional RapidOCR runtime.

## Features

- Username/password accounts with secure, revocable sessions.
- Per-user document and search isolation.
- PDF, image, Excel, and CSV processing pipelines.
- Digital PDF text extraction with a per-page OCR fallback.
- Multi-page PDFs, multiple Excel sheets, and CSV delimiter detection.
- LLM extraction of invoice number, date, supplier, customer, subtotal, tax, total, currency, and line items.
- Confidence and source values for extracted fields.
- Validation for missing fields, non-numeric or negative amounts, duplicate invoices, and subtotal/tax/line-item/total mismatches.
- Platform-provided DeepSeek key with a per-user quota, or a user-supplied DeepSeek, Groq, or Ollama key.
- Automatic fallback to the platform DeepSeek key when a user has not saved their own DeepSeek key.
- Encrypted storage of user API keys.
- Keyword and local semantic search.
- Next.js workspace, invoices page, and provider settings page.
- Processing indicators and automatic status refresh.

## Project structure

```text
backend/        FastAPI application, processing, extraction, validation, auth, tests
frontend/       Next.js web application
scripts/        Provider check and evaluation scripts
docs/           Architecture and database schema documentation
data/           Upload storage and evaluation output
repos/          Standalone backend and frontend repos for deployment
.env.example    Backend environment template
requirements.txt
```

The original combined project can be run locally from this directory. Standalone deployment copies live in `repos/doc-intel-backend` and `repos/doc-intel-frontend`; each has its own README.

## Prerequisites

- Python 3.11 or newer (3.13 tested)
- Node.js 20 or newer
- MongoDB Atlas or another MongoDB instance is optional for local development
- A DeepSeek API key for the platform built-in provider, or provider keys saved by users

## Backend setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate the key used to encrypt user API keys:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Add the generated value to `.env` as `APP_ENCRYPTION_KEY`. Then set the values you need, including `MONGO_URI` and `DEEPSEEK_API_KEY`.

Start the API:

```powershell
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

- API: `http://localhost:8000`
- Swagger docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/api/v1/health`

Without `MONGO_URI`, the application uses an in-memory mongomock database. All data resets when the process exits.

## Frontend setup

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

The frontend runs at `http://localhost:3000`. Use `localhost`, not `127.0.0.1`, so cookies and CORS match.

Open `http://localhost:3000/login` and create an account. There is no default account.

`NEXT_PUBLIC_API_URL` defaults to `http://localhost:8000/api/v1`. Set it in `.env.local` if your API runs elsewhere. The frontend example also sets `NEXT_PUBLIC_MAX_UPLOAD_BYTES` and `NEXT_PUBLIC_MAX_TOTAL_UPLOAD_BYTES` to 4 MB; keep them aligned with the backend.

## Configuration

Backend variables are documented in `.env.example`. The main ones are:

| Variable | Purpose |
|---|---|
| `MONGO_URI` | MongoDB connection string. Leave empty for in-memory mongomock. |
| `MONGO_DATABASE` | Database name. |
| `APP_ENCRYPTION_KEY` | Fernet key used to encrypt user provider keys. Required. |
| `DEEPSEEK_API_KEY` | Platform built-in DeepSeek key. |
| `DEEPSEEK_BASE_URL` | DeepSeek API base URL. |
| `DEEPSEEK_MODEL` | DeepSeek model name. Defaults to `deepseek-flash` (vision-capable). |
| `BUILTIN_DAILY_LIMIT` | Built-in extractions per user per day. Default 3. |
| `BUILTIN_PER_MINUTE_LIMIT` | Built-in extractions per user per minute. Default 2. |
| `SESSION_COOKIE_NAME` | Session cookie name. Default `di_session`. |
| `SESSION_TTL_SECONDS` | Session lifetime. Default 7 days. |
| `SESSION_COOKIE_SECURE` | Set true on HTTPS deployments. |
| `SESSION_COOKIE_SAMESITE` | Cookie same-site policy. Default `lax`. |
| `BCRYPT_ROUNDS` | Password hashing cost. |
| `CORS_ORIGINS` | Comma-separated frontend origins. |
| `UPLOAD_DIR` | Local upload directory. |
| `MAX_UPLOAD_BYTES` | Maximum upload size per file. Default 4 MB. |
| `MAX_TOTAL_UPLOAD_BYTES` | Maximum total size for one multi-file upload. Default 4 MB. |
| `MAX_PDF_PAGES` | Maximum PDF page count. |
| `WORKER_CONCURRENCY` | Local background worker count. |

The frontend enforces the same upload limits before sending a request (`NEXT_PUBLIC_MAX_UPLOAD_BYTES` and `NEXT_PUBLIC_MAX_TOTAL_UPLOAD_BYTES`) and shows a clear message when a selection is too large. The defaults are 4 MB per file and 4 MB per upload, below Vercel's 4.5 MB request-body limit. Change the backend and frontend values together.

`LLM_PROVIDER` and `LLM_FALLBACKS` are used by the command-line scripts only. The web application resolves the provider per user.

Never commit `.env`. The file is gitignored.

## How processing works

1. A user uploads one or more files.
2. The backend stores the original upload and creates a document record.
3. A background worker parses the document, extracts text or spreadsheet data, and calls the selected LLM provider.
4. The extracted invoice is validated.
5. The document is marked completed, needs review, or failed.
6. The frontend polls the document and displays the status and extracted fields.

Built-in provider usage is counted per user against the daily and per-minute limits. Exhausted quota fails the document with an explanatory error. User-supplied keys are not subject to the application quota.

If a user selects own DeepSeek mode but has no saved DeepSeek key, the backend falls back to the platform `DEEPSEEK_API_KEY` from the environment. The fallback uses the platform base URL and model and counts against the built-in quota; user-supplied base URLs are ignored so the platform key is never sent to an arbitrary endpoint. Groq requires a user key, while Ollama requires only a base URL. A saved key that cannot be decrypted fails with a clear error instead of silently falling back.

Original uploads are retained for explicit reprocessing. The local background queue is not durable across restarts.

## API overview

Authentication:

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/logout`

Documents and search, authenticated and owner-scoped:

- `POST /api/v1/documents`
- `GET /api/v1/documents`
- `GET /api/v1/documents/{id}`
- `GET /api/v1/documents/{id}/status`
- `GET /api/v1/documents/{id}/history`
- `PATCH /api/v1/documents/{id}/fields`
- `POST /api/v1/documents/{id}/reprocess`
- `POST /api/v1/search/semantic`

Provider settings, authenticated:

- `GET /api/v1/settings/providers`
- `PUT /api/v1/settings/providers`

Public:

- `GET /api/v1/health`

## OCR

Install the optional OCR runtime to process scanned PDFs and images:

```powershell
python -m pip install rapidocr-onnxruntime
```

Without it, digital PDFs and spreadsheets still work. Scanned inputs fail with a clear processing error.

## Tests

```powershell
python -m pytest backend/tests -q
cd frontend
npm run lint
npm run build
```

Tests use mongomock, a test encryption key, and an injected fake LLM provider. They do not call paid APIs or the configured Atlas database.

## Evaluation

```powershell
python scripts/evaluate.py --data-dir data/labeled
```

Place each document beside a JSON sidecar named `<filename>.<extension>.json`, for example `invoice.pdf.json`, containing the expected fields:

```json
{"invoice_number": "A-10", "total": 42.5}
```

The script writes accuracy, processing time, success rate, and failure rate to `data/evaluation-report.json`. The current report contains zero evaluated records until a labeled dataset is provided.

## Deployment

The frontend can be deployed to Vercel as a standard Next.js project. Set `NEXT_PUBLIC_API_URL` to the backend API URL. The built-in 4 MB per-file and 4 MB per-upload limits are below Vercel's 4.5 MB function request-body limit, so users receive a client-side validation message instead of a platform 413 error.

The current backend uses an in-process worker queue and local upload storage. It is suitable for a long-running host such as Render, Railway, Fly.io, or a container platform with a persistent disk. It is not ready for Vercel serverless functions as-is: background workers do not continue after a response, and the local filesystem is ephemeral. A Vercel deployment of the backend requires synchronous processing, GridFS or object storage for uploads, reduced upload/page limits, and no OCR.

Standalone deployment repos:

- `repos/doc-intel-backend`
- `repos/doc-intel-frontend`

Each contains its own README, `.env.example`, and `.gitignore` for use as a separate GitHub repository.

## Limitations

- The local background queue is not durable across restarts.
- Duplicate detection scans the user's document hashes per job.
- Semantic search uses deterministic feature hashing, not a learned embedding model.
- The evaluation report currently has no measured data.
- OCR requires an optional dependency.
- There is no password reset, login throttling, admin role, or key rotation flow.
- PDF-to-PDF and PDF-to-Excel cross-document verification are not implemented.
- Documents created before authentication have no owner and remain hidden.

## Security notes

- Passwords are bcrypt hashed.
- Sessions use HttpOnly, SameSite cookies and hashed opaque tokens in MongoDB.
- User API keys are encrypted at rest with `APP_ENCRYPTION_KEY`.
- Full API keys are never returned by the API.
- Documents, searches, and provider settings are scoped to the authenticated user.
- Set `SESSION_COOKIE_SECURE=true` on HTTPS.
- Keep `APP_ENCRYPTION_KEY` stable. Changing it makes saved user keys unreadable.
- Review provider spend limits and rotate credentials before a public deployment.

## AI-assisted development

AI-assisted implementation was used. Extraction output should be reviewed before use in consequential financial workflows. The extraction prompts are defined in `backend/app/extraction/prompts.py`.
