# Architecture

```mermaid
flowchart LR
    UI[Next.js UI<br/>login, workspace, invoices, settings] -->|HttpOnly session cookie| API[FastAPI]
    API --> AUTH[Users + sessions<br/>bcrypt, hashed tokens]
    AUTH --> DB[(MongoDB / mongomock)]
    API --> DB
    API --> Q[Async worker queue]
    Q --> P[PDF, image, spreadsheet parsers]
    P --> OCR[RapidOCR optional]
    Q --> PS[Per-user provider service]
    PS --> BUILTIN[Platform DeepSeek<br/>3/day + 2/minute per user]
    PS --> OWN[User DeepSeek / Groq / Ollama<br/>Fernet-encrypted keys]
    BUILTIN --> LLM[LLM call]
    OWN --> LLM
    LLM --> V[Invoice validation]
    V --> DB
    API --> S[Keyword + local semantic search]
    S --> DB
```

Accounts use username/password registration. Passwords are bcrypt hashed; sessions are opaque random tokens stored only as SHA-256 hashes in MongoDB and delivered in an HttpOnly, SameSite=Lax cookie. Every document, search, and provider-settings API requires a valid session and is scoped to the owning user; health remains public.

Uploads are stored under `data/uploads/`; the API creates a document record owned by the current user and queues background processing. Workers extract text page-by-page for PDFs, OCR only image inputs or pages without a text layer, parse all workbook sheets, resolve that user's provider configuration, call the selected LLM, validate the result, and persist the outcome and history. Original uploads remain available for reprocessing.

Provider resolution is per user:

- **Built-in:** the server-managed `DEEPSEEK_API_KEY` is used after atomically reserving a slot in the user's daily and per-minute MongoDB counters. Limits default to 3/day and 2/minute; exhausted quotas fail the document with a clear error.
- **Own key:** the user's selected DeepSeek, Groq, or Ollama entry is decrypted with `APP_ENCRYPTION_KEY` (Fernet); no app-imposed quota applies. Keys are stored encrypted and only a masked hint is returned by the API.
- No fallback chain is used at request time, so provider failures surface instead of silently switching to another key or mock output.

MongoDB is used when `MONGO_URI` is configured and reachable; otherwise the app uses in-memory mongomock. The built-in semantic index uses deterministic feature hashing and cosine similarity; it is a reproducible baseline, not a production embedding model. Redis/Celery and a managed vector database remain documented production scaling options.

Security baseline: passwords are bcrypt hashed, sessions are hashed and revocable, user API keys are encrypted at rest, document/search/settings APIs are authenticated and owner-scoped, uploads are extension-allowlisted and size-limited, and extraction prompts treat document text as untrusted. Documents created before authentication remain hidden. Deployments should still add login throttling, password reset, malware scanning, rate limits beyond the built-in quota, encryption in transit, durable worker infrastructure, and observability.
