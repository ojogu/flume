# Authentication

Flume has two kinds of caller, and each gets its own mechanism.

| Caller | Mechanism | Used on |
|--------|-----------|---------|
| Developers' code | API key in `X-API-Key` | `/v1` |
| People using the dashboard | JWT in `Authorization: Bearer` | `/internal` |
| Anonymous web visitors | Short-lived session key, sent as an API key | `/v1` |

---

## API keys

### Structure

```
flm_x9k2mPqR7nJwLvT4hYcB3dFe...
└┬┘ └──────────┬──────────────┘
prefix    random secret, secrets.token_urlsafe(32)
```

- **Prefix.** Makes a leaked key recognisable in logs and commits, and lets secret
  scanners detect it. Set by `API_KEY_PREFIX`.
- **Secret.** 256 bits of randomness.

There is no test or live marker, because there is no sandbox environment.

### Creating a key

1. Generate the secret and build the full key.
2. Store its **SHA-256 hash** and a **display prefix** (`flm_` plus the first 8
   characters), so users can tell keys apart in the dashboard.
3. Show the full key once. It is never stored and cannot be recovered.

### Checking a key

```mermaid
flowchart LR
  A["X-API-Key header"] --> B["SHA-256"]
  B --> C{"Active key with<br/>this hash?"}
  C -->|no| X["401"]
  C -->|yes| D{"Expired?"}
  D -->|yes| X
  D -->|no| E["Update last_used_at<br/>and continue"]
```

**Why SHA-256 and not bcrypt.** Slow hashes protect short, guessable passwords. A
256-bit random secret cannot be guessed, and a fast deterministic hash lets the
key be found with one indexed lookup.

### Stored fields

| Field | Purpose |
|-------|---------|
| `user_id` | Owner |
| `name` | Label chosen by the user. `web` is reserved. |
| `key_hash` | SHA-256 of the full key, unique |
| `key_prefix` | Shown in the dashboard |
| `status` | `active` or `revoked` |
| `expires_at` | Optional |
| `last_used_at` | Updated on each successful check |

Keys have no scopes: see [ADR 006](../ADRs/006-scope-design.md). For one account
holding many keys, see [ADR 002](../ADRs/002-api-key-hierarchy.md).

### Anonymous web sessions

Visitors who have not signed in get a `web_` session key that expires after 35
days and allows 5 jobs a month. These keys belong to a shared system user.
Signed-in web jobs use no key at all; they are owned by `user_id`.

---

## Dashboard sign-in

Users sign in with **Google** or a **magic link**. Both end the same way: the
server issues a short-lived access token and a longer-lived refresh token.

![Dashboard auth flow diagram](images/dashboard-auth-flow.png)

### Why passwordless

- **People sign in rarely.** They come to manage keys or check jobs. Passwords for
  infrequent use mean constant "forgot password" requests.
- **Nothing to leak.** There is no user password to crack if the database leaks.
- **Less to build.** No reset flow, no complexity rules.
- **Google login is expected** of developer tools.

The one exception is `POST /auth/login`, an email and password route for accounts
that have a password hash, used for admin sign-in.

### Email is the identity

Google and magic-link sign-ins that return the same email reach the same account.
The method only proves ownership of the address. The first successful sign-in
creates the account.

### Magic link

A random token is stored with a 15-minute expiry and emailed as a link. It works
once.

**The tradeoff is deliverability.** It needs an email provider (Resend) with
correct SPF and DKIM, or links land in spam.

![Magic link flow diagram](images/magic-link.png)

*The code differs from the diagram in one detail: the request is a `GET`.*

### Google OAuth

The standard code flow: exchange the code for an ID token, verify it on the server,
then find or create the user by email.

![OAuth flow diagram](images/oauth.png)

*In the code the callback route is `/internal/auth/callback`.*

### Tokens

- Access and refresh tokens are JWTs. A `refresh` flag stops one being used as the
  other.
- Each has a unique `jti`. Refreshing or logging out adds the old refresh token's
  `jti` to a Redis blacklist.
- After Google or magic-link sign-in, tokens reach the frontend as URL parameters
  on `/callback`, which stores them in `localStorage`.

![JWT flow diagram](images/jwt.png)

*This diagram shows the general pattern. Refresh is `GET /internal/auth/refresh-token`.*

## Where the code is

| Concern | File |
|---------|------|
| Key creation and checks | `backend/src/service/api.py` |
| JWTs, OAuth and magic-link flow | `backend/src/auth/service.py` |
| Magic-link tokens | `backend/src/service/user.py` |
| Route dependencies | `backend/src/core/dependency.py` |
