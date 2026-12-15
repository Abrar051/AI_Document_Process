# System Design - Document Intelligence System

## 1. What the system does

The system accepts business documents (invoices), extracts structured invoice data with AI, checks the extracted data for common errors, and stores the results so users can review, correct, and search them.

Supported file types:

- PDF
- Images: JPG, JPEG, PNG, TIF, TIFF
- Spreadsheets: XLSX, XLS, CSV

Live deployment:

- Frontend: https://aidocfrontend.vercel.app
- Backend API: https://aidocbackend.vercel.app

## 2. Main components

| Component | Technology | Responsibility |
| --- | --- | --- |
| Frontend | Next.js 15 / React / TypeScript on Vercel | Login/register, upload documents, show processing status, review and correct fields, browse extracted invoices, search, manage provider settings |
| Backend API | FastAPI on Vercel | Authentication, upload validation, document storage, processing, validation, search, per-user provider and quota handling |
| Database | MongoDB Atlas | Stores users, sessions, documents, original files, history, provider settings, and quota counters |
| AI provider | DeepSeek (`deepseek-flash`) | Reads images, PDFs, and spreadsheets and returns structured invoice JSON |
| Frontend proxy | Next.js rewrite (`BACKEND_ORIGIN`) | Sends `/api/v1/*` calls from the frontend domain to the backend so cookies stay first-party |

## 3. How the system works

```mermaid
flowchart TD
    U["User"] --> FE["Next.js frontend"]
    FE --> AUTH{"Logged in?"}
    AUTH -->|No| LOGIN["Register or login"]
    LOGIN --> API_AUTH["FastAPI auth endpoint"]
    API_AUTH --> DB[("MongoDB Atlas")]
    API_AUTH --> COOKIE["Set HttpOnly session cookie"]
    COOKIE --> AUTH
    AUTH -->|Yes| PAGES["Workspace, Invoices, Provider Settings"]
    PAGES --> UPLOAD["Upload one or more files<br/>PDF, JPG, PNG, TIFF, XLSX, XLS, CSV"]
    UPLOAD --> CHECK["Backend checks file type and size<br/>max 4 MB per file, 4 MB total"]
    CHECK -->|Invalid| ERR["Return clear error message"]
    CHECK -->|Valid| STORE["Save original file bytes in MongoDB<br/>create document record"]
    STORE --> PROCESS["Start document processing"]
    PROCESS --> PROVIDER{"Selected provider"}
    PROVIDER -->|Built-in DeepSeek| QUOTA{"Daily and minute limit OK?<br/>3 per day, 2 per minute"}
    QUOTA -->|No| FAIL["Mark document failed<br/>show limit error"]
    QUOTA -->|Yes| SEND["Send document to DeepSeek"]
    PROVIDER -->|Own API key| SEND
    SEND --> TYPE{"File type"}
    TYPE -->|JPG, PNG, GIF, WebP| VISION["Send image directly to vision model<br/>deepseek-flash"]
    TYPE -->|TIFF or TIF| CONVERT["Convert to PNG<br/>then send as image"]
    TYPE -->|PDF| FILES_PDF["Upload to DeepSeek Files API<br/>purpose text_recognition"]
    TYPE -->|CSV, XLS, XLSX| FILES_DATA["Upload to DeepSeek Files API<br/>purpose user_data"]
    VISION --> LLM["DeepSeek returns structured invoice JSON"]
    CONVERT --> LLM
    FILES_PDF --> LLM
    FILES_DATA --> LLM
    LLM --> VALIDATE["Validate required fields, numbers,<br/>totals, line items, and duplicates"]
    VALIDATE --> STATUS{"Any validation issue?"}
    STATUS -->|Yes| REVIEW["Status: needs_review<br/>user reviews and corrects fields"]
    STATUS -->|No| DONE["Status: completed"]
    FAIL --> DB
    REVIEW --> DB
    DONE --> DB
    DB --> PAGES
    PAGES --> SEARCH["Keyword search or semantic search"]
    SEARCH --> DB
```

## 4. Data stored in MongoDB

| Collection | What it stores |
| --- | --- |
| `users` | Username and bcrypt password hash |
| `sessions` | SHA-256 hash of session token and expiry time |
| `provider_settings` | Per-user mode (built-in or own key), encrypted API keys, model, and base URL |
| `usage_counters` | Per-user built-in quota counts for the current day and minute |
| `documents` | File metadata, status, extracted text, invoice JSON, validation issues, and search embedding |
| `document_files` | Original uploaded file bytes, kept for reprocessing |
| `history` | Audit trail: uploaded, processed, corrected, reprocess requested, failed |

## 5. Provider and quota logic

Each user can use one of two modes:

1. **Platform built-in DeepSeek** (default): uses the server `DEEPSEEK_API_KEY` with model `deepseek-flash`. Each user gets 3 extractions per day and 2 per minute. When the limit is reached, the document is marked failed with a clear error message.
2. **Own API key**: the user saves a DeepSeek, Groq, or Ollama key in Provider Settings. Keys are encrypted with Fernet (`APP_ENCRYPTION_KEY`) before being stored and are never returned in full. Own-key usage does not count against the built-in quota.

If a user chooses DeepSeek in own-key mode but has not saved a key, the platform DeepSeek key is used with the built-in quota. The platform base URL and model are always used in that fallback so the platform key cannot be redirected.

## 6. AI extraction flow

- **Images (JPG, PNG, GIF, WebP):** sent directly to DeepSeek `deepseek-flash` as inline base64 vision input. TIFF/TIF images are converted to PNG first.
- **PDFs:** uploaded to the DeepSeek Files API with `purpose=text_recognition`, then referenced by `file_id` in the chat request. This also covers scanned PDFs without local OCR.
- **CSV, XLS, XLSX:** uploaded to the DeepSeek Files API with `purpose=user_data`.
- Local parsing is still used to store searchable text for PDFs and spreadsheets. Local OCR (`rapidocr_onnxruntime`) is skipped for DeepSeek and is only needed for text-only providers (Groq, Ollama).
- The model is instructed to return JSON matching the invoice schema and to use `null` for missing values instead of inventing data. Each field includes `value`, `confidence`, and `source`.

## 7. Validation rules

A document is marked `needs_review` when any rule finds an issue:

- Required fields are missing (`invoice_number`, `invoice_date`, `supplier_name`, `total`, `currency`).
- Amount fields are not numeric or are negative.
- `subtotal + tax` does not equal `total`.
- The sum of line item amounts does not equal `subtotal`.
- A duplicate invoice already exists for the same user (same normalized supplier and invoice number).

Users can correct fields in the UI; saving corrections re-runs validation. Failed or completed documents can be reprocessed from the original stored file.

## 8. Local vs Vercel behavior

- **Locally:** processing can run through an in-process background queue (`PROCESSING_MODE=auto` when the `VERCEL` variable is not set). Uploaded bytes are stored in MongoDB `document_files`.
- **On Vercel:** Vercel sets `VERCEL=1`, so processing runs synchronously inside the request before the response returns. Background threads are not used because serverless functions may freeze after responding.
- MongoDB is required on Vercel; the app fails at startup instead of silently using in-memory mongomock.
- Upload limits are 4 MB per file and 4 MB per upload, below Vercel's 4.5 MB request-body limit. The Vercel function maximum duration is 300 seconds.

## 9. Security

- Passwords are hashed with bcrypt.
- Sessions use random tokens stored as SHA-256 hashes; the raw token is kept in an `HttpOnly`, `Secure`, `SameSite=Lax` cookie.
- Documents, history, search, and provider settings are scoped to the logged-in user; other users' records return 404.
- Provider API keys are encrypted at rest with `APP_ENCRYPTION_KEY` and only a masked hint is returned.
- Uploads are checked for allowed extensions and size limits.
- Document text is treated as untrusted data in extraction prompts to reduce prompt-injection risk.

## 10. Known limitations and future work

- `data/evaluation-report.json` currently has no measured metrics because no labeled dataset has been added yet.
- PDF-to-PDF and PDF-to-Excel cross-document verification are not implemented.
- Duplicate detection uses supplier name plus invoice number only.
- Semantic search uses a local deterministic feature-hashing vector, not a trained embedding model or vector database.
- The local background queue is in-process and not durable across restarts.
- There is no login rate limiting, password reset, admin role, or key rotation flow yet.
- Image and scanned PDF extraction depends on DeepSeek; text-only providers need the optional local OCR package.

## 11. AI-assisted development

AI-assisted tools were used to design, implement, and document this project. The extraction prompt and JSON schema instructions are defined in `backend/app/extraction/prompts.py`. Extracted output should be reviewed before being used in financial workflows.
