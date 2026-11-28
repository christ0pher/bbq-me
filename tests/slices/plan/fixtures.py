PLAN = """\
# Plan: Auth rework

We split token handling out of the session code.

## Database schema {#db}
risk: low
effort: S
files: migrations/0002_tokens.sql (new)

Add the tokens table.

## Extract token service {#token-service}
depends: db
risk: medium

TokenService issues and verifies tokens.

### Details
Uses the `tokens` table.

### Changes
- `src/auth/token.py` (new): TokenService
- `src/auth/session.py` (modify): use TokenService

### Example
```diff src/auth/session.py
-    token = jwt.encode(claims, key)
+    token = tokens.issue(claims)
```

## Wire up the API {#api}
depends: token-service

Expose `/token`.
"""
