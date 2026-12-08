# Schnellstart (Lokal)

## Voraussetzungen

- Docker + Docker Compose (empfohlen fuer den kompletten Stack)
- Optional fuer Dev: Node.js (npm) fuer `frontend/`

## Option A (Empfohlen): Docker Compose (Same-Origin Web + API + WS)

Der Compose-Stack liefert das Frontend per Nginx unter **einer Origin** aus (kein CORS noetig).

1. Env-Datei setzen (RS256, API auf Host-Port 18000):

   ```bash
   cp .env.e2e.rs256 .env
   ```

2. Stack bauen + starten:

   ```bash
   docker compose up -d --build
   docker compose ps
   ```

3. Browser oeffnen:

   - Web (SPA): `http://localhost:8080`
   - Token-Login (Dev): `http://localhost:8080/login-token`

4. Dev-Token erzeugen (RS256, passend zu `config/jwks.public.json`):

   Erzeuge eine **lokale** private JWK Datei (nur fuer Dev, nicht committen):

   ```bash
   cat >/tmp/heilkom_k1.private.jwk.json <<'EOF'
   {"kty":"RSA","kid":"k1","n":"paO_571NMwFw85S2PEJ8a9Ta8M5q1ZeqvQey6nM_YjVeQWtS30PotlndqwdTVQe6tpG8EJXAGoe8UylurjnAMLjyX9glhc4qteTZL00QDjkO3nx1RnCGFV-gEcwUMBBLraahfjDZLU7aoauQXp7SrzhnVseuV1P1k-j6NnTm29E","e":"AQAB","d":"iK99ED3Nc9avn8HLNCTlSZKH7YlY7dNPaNfuk7vwxRknI7Lt2yHN6pRz8MuFv7g2IqxWVhVNRldWWAXruMgdSINXn5C-e4ZzXsaEGfAlpVbXtoG9FIW97lG4jtMyfu3ZdAd38bwCevysNOJIUt-Dfb6270q1MAzjC-ytWD4Bb7U"}
   EOF
   ```

   Dann Token minten:

   ```bash
   # Heilpraktiker (Chat / treatment)
   PYTHONPATH=src python3 -m heilkom.token_cli \
     --mode RS256 \
     --private-jwk-path /tmp/heilkom_k1.private.jwk.json \
     --tenant tenantA \
     --actor hpA \
     --role PRACTITIONER \
     --purpose treatment \
     --issuer heilkom \
     --audience heilkom-api

   # Admin (Compliance/DSAR)
   PYTHONPATH=src python3 -m heilkom.token_cli \
     --mode RS256 \
     --private-jwk-path /tmp/heilkom_k1.private.jwk.json \
     --tenant tenantA \
     --actor adminA \
     --role PRACTICE_ADMIN \
     --purpose compliance \
     --issuer heilkom \
     --audience heilkom-api
   ```

5. Token in `http://localhost:8080/login-token` einfuegen (ohne `Bearer ` Prefix).

## Option B: Dev-Frontend mit Vite (separater Port, Proxy auf API)

1. Backend via Compose laufen lassen (wie Option A).
2. Frontend Dev-Server starten (Port frei waehlbar, z.B. 5181):

   ```bash
   cd frontend
   npm install
   HEILKOM_DEV_API_URL="http://127.0.0.1:18000" npm run dev -- --port 5181 --strictPort
   ```

3. Browser: `http://localhost:5181/login-token`

## Troubleshooting

- **401 / invalid_token_signature / unknown_kid**
  - RS256: `kid` muss zu einem Key in `config/jwks.public.json` passen.
  - Issuer/Audience muessen passen (`iss`, `aud`).

- **WebSocket bleibt "Offline — Polling aktiv"**
  - Proxy: bei Compose ist `/ws` ueber Nginx eingerichtet.
  - Direkter API-Port: WS laeuft unter `http://localhost:18000/ws?ticket=...`.

- **Ports belegt**
  - Compose: passe `HEILKOM_HTTP_PORT` und `HEILKOM_WEB_PORT` in `.env` an.
  - Vite: starte mit `npm run dev -- --port 5181`.

## Managed SaaS Profiles (staging/prod)

Fuer SaaS-Umgebungen liegen versionierte ENV-Beispiele im Repo:

- `config/env/staging.env.example`
- `config/env/prod.env.example`

Wichtige Produktionsdefaults:

- `HEILKOM_ENV=production`
- `HEILKOM_DEV_TOKEN_LOGIN=false`
- `HEILKOM_ALLOW_HEADER_AUTH=false`
- `HEILKOM_STORAGE_BACKEND=s3`
- `HEILKOM_DATA_AT_REST_MODE=managed_tde`
