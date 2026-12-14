# Database schema

All collections live in `MONGO_DATABASE`. Without `MONGO_URI`, mongomock is used and data resets when the process exits.

## `users`

- `_id`: MongoDB ObjectId, exposed as the user `id`.
- `username`: display name (3–32 characters).
- `username_key`: case-folded username, unique.
- `password_hash`: bcrypt hash; plaintext passwords are never stored.
- `created_at`, `updated_at`, `last_login_at`: UTC timestamps.

Index: unique `username_key`.

## `sessions`

- `token_hash`: SHA-256 hash of the opaque session token; the raw token lives only in the HttpOnly cookie.
- `user_id`: string user id.
- `created_at`, `expires_at`: UTC timestamps.
- `user_agent`: optional request user agent.

Indexes: unique `token_hash`; TTL on `expires_at`; `(user_id, expires_at)`. Lookups also check `expires_at > now` because TTL deletion is best-effort.

## `documents`

- `_id`: MongoDB ObjectId, exposed as API `id`.
- `user_id`: owning user id (string). Documents created before authentication have no `user_id` and are never returned to any user.
- `filename`, `content_type`, `size_bytes`: original upload metadata.
- `status`: `queued`, `processing`, `completed`, `needs_review`, or `failed`.
- `created_at`, `updated_at`: UTC timestamps.
- `metadata`: page/sheet processing details and the private original upload path.
- `extracted_text`: searchable source text.
- `invoice`: structured invoice fields, each `{value, confidence, source}`; `line_items` is an array.
- `validation_issues`, `needs_review`, `error`: validation and processing state.
- `embedding`: deterministic local vector used for candidate ranking.
- `duplicate_hash`: normalized supplier + invoice number fingerprint, scoped per user.

Indexes: creation time, status, text index on `filename`/`extracted_text`, `(user_id, created_at)`, `(user_id, status)`, `(user_id, duplicate_hash)`.

## `history`

- `document_id`, `user_id`: owner-scoped document reference.
- `action`, `details`: audit event (upload, processed, corrected, reprocess requested, failed).
- `created_at`: UTC timestamp.

Indexes: `(document_id, created_at)` and `(user_id, document_id, created_at)`.

## `provider_settings`

One document per user:

- `user_id`: unique.
- `mode`: `builtin` or `own`.
- `provider`: selected own provider (`deepseek`, `groq`, `ollama`) or `null` in built-in mode.
- `providers`: per-provider entries with `encrypted_api_key` (Fernet ciphertext), `api_key_hint` (masked), `base_url`, `model`, and `updated_at`.
- `created_at`, `updated_at`: UTC timestamps.

Index: unique `user_id`. Full API keys are never stored in plaintext and never returned by the API.

## `usage_counters`

Per-user built-in quota counters:

- `user_id`, `kind` (`builtin_daily` or `builtin_minute`), `window` (UTC `YYYY-MM-DD` or `YYYY-MM-DDTHH:MM`).
- `count`: number of reserved extractions.
- `created_at`, `updated_at`, `expires_at`: timestamps.

Indexes: unique `(user_id, kind, window)` and TTL on `expires_at`. Counters are incremented atomically; limits come from `BUILTIN_DAILY_LIMIT` and `BUILTIN_PER_MINUTE_LIMIT`.
