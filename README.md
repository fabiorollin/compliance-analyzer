# Compliance Log Analyzer

LLM-powered review of audit logs from a regulated voice-trading platform.
A compliance officer or CISO opens this app, clicks one button, and gets a
plain-English summary of what happened in the audit log over the last seven days
— including anomalies flagged for human review.

> Built to demonstrate the pattern: **mock data, real architecture.**
> No API key required to run the demo — the backend serves a high-quality
> canned response when `ANTHROPIC_API_KEY` is unset.

## What it does

- Ingests a realistic mock audit log (~250 events spanning 7 days)
- Aggregates: total events, severities, categories, suspicious-IP hits
- On demand, sends the events + stats to Claude with a constrained prompt
- Returns: 2–3 sentence executive summary + key findings + flagged anomalies
- Frontend renders it as a CISO-readable report in ~2 seconds

## Stack

| Layer | Choice | Why |
|---|---|---|
| Backend | FastAPI · Python 3.12 | Fast iteration, typed responses, async-ready |
| LLM | Anthropic Claude (Sonnet 4.5) | Accurate at structured-JSON output for compliance-style writeups |
| Frontend | React 19 · Vite · Tailwind 4 | Same stack as the rest of the portfolio |
| Animation | Framer Motion | Smooth transitions on the analysis panel |
| Local dev | Docker Compose | Single command to run the whole app |
| Production | EKS · Nginx · shared ALB | Same cluster as the rest of the portfolio, ~$0 added |

## Quick start (local)

```bash
# Optional — without it the backend uses a canned response
cp .env.example .env
# then edit .env and set ANTHROPIC_API_KEY=sk-ant-xxx

# Bring up both services
docker compose up --build
```

Open <http://localhost:8080>. Click **"Generate AI compliance summary."**

## Quick start (frontend dev with hot reload)

If you want hot-reload on the React side while still using the dockerized backend:

```bash
# Terminal 1 — backend in docker
docker compose up backend

# Terminal 2 — frontend in dev mode (proxies /api to backend on :8000)
cd frontend
npm install
npm run dev
```

Then open <http://localhost:5173>.

## How the LLM call works

The backend constructs a strict prompt:

- **System prompt:** *"You are a compliance analyst… output STRICT JSON matching the schema… no markdown fences."*
- **User prompt:** aggregated stats + a sliced list of audit events (capped to keep the request small)
- **Response:** parsed as JSON, validated, returned as a typed `AnalyzeResponse`

If the API call fails or no key is set, the backend falls back to a hand-crafted high-quality canned response that's structurally identical — so the demo always works.

## Mock audit data — what's in it

`backend/mock_audit_data.py` generates ~250 events spanning 7 days, including:

- **Routine activity** — business-hours logins, daily DB queries, scheduled CI deploys
- **Privileged ops** — kubectl exec sessions tied to ticket IDs (compliant with policy)
- **Compliance access** — voice-recording reads by the compliance team during an open MiFID II case
- **4 deliberately planted anomalies:**
  1. Failed-login burst from a known TOR exit IP (credential stuffing pattern)
  2. After-hours voice-recording access (legitimate but flagged for audit)
  3. Privileged role assumed without ticket reference
  4. Secret read from non-corporate IP (possible compromised credentials)

The LLM should flag all four and explain why, with concrete evidence.

## Deploy to EKS

### Prereqs

- ECR repos: `compliance-analyzer-backend`, `compliance-analyzer-frontend`
- Route 53 ALIAS record for `compliance.fabiorollin.com` → existing shared ALB
- Wildcard ACM cert (`*.fabiorollin.com`) — already covers it

### One-time

```bash
# Create ECR repos
aws ecr create-repository --repository-name compliance-analyzer-backend  --region us-east-1
aws ecr create-repository --repository-name compliance-analyzer-frontend --region us-east-1

# Optional: create the Anthropic API key secret
kubectl create namespace compliance-analyzer
kubectl create secret generic anthropic-api -n compliance-analyzer \
  --from-literal=api-key=sk-ant-xxxxx
```

### Per-deploy

```bash
ECR=807291695385.dkr.ecr.us-east-1.amazonaws.com
TAG=$(date +%Y%m%d-%H%M)

aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin $ECR

# Backend
docker build -t $ECR/compliance-analyzer-backend:$TAG  ./backend
docker push  $ECR/compliance-analyzer-backend:$TAG

# Frontend
docker build -t $ECR/compliance-analyzer-frontend:$TAG ./frontend
docker push  $ECR/compliance-analyzer-frontend:$TAG

# Apply manifests (first deploy only)
kubectl apply -f k8s/compliance-analyzer.yaml

# Roll the new images
kubectl set image deploy/backend  "backend=$ECR/compliance-analyzer-backend:$TAG"   -n compliance-analyzer
kubectl set image deploy/frontend "frontend=$ECR/compliance-analyzer-frontend:$TAG" -n compliance-analyzer
kubectl rollout status deploy/backend  -n compliance-analyzer
kubectl rollout status deploy/frontend -n compliance-analyzer
```

Hard-refresh `https://compliance.fabiorollin.com` after rollout.

## Cost

- 2 small pods (backend ~50m/128Mi, frontend ~25m/32Mi) — fits inside your existing EKS Auto Mode capacity
- Shared ALB via `alb.ingress.kubernetes.io/group.name: fabiorollin-shared` — no new ELB charge
- Anthropic API: ~$0.003 per analysis call with Claude Sonnet — even hourly = ~$2/month
- ECR storage: <$1/month for both images

**Net: ~$1–3/month** added on top of your existing cluster.

## File layout

```
compliance-analyzer/
├── backend/
│   ├── Dockerfile
│   ├── main.py                 # FastAPI app
│   ├── mock_audit_data.py      # ~250 realistic events with planted anomalies
│   └── requirements.txt
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf              # gzip + cache + proxy /api → backend
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js          # dev proxy /api → localhost:8000
│   └── src/
│       ├── App.jsx             # Single-component app
│       ├── main.jsx
│       └── index.css           # Tailwind + base palette
├── k8s/
│   └── compliance-analyzer.yaml  # Namespace + 2 Deployments + 2 Services + Ingress
├── .env.example
├── docker-compose.yaml
└── README.md
```

## What this project demonstrates

For a Solutions Engineer / platform engineer / AI-curious portfolio:

- **LLM integration with graceful fallback** — production pattern of "API key optional, demo always works"
- **Strict JSON output from an LLM** — system prompt + schema + parsing + validation
- **Cost-aware prompt design** — bounded payload size, max-tokens, single round-trip
- **Compliance-domain framing** — MiFID II / SOC 2 / SOX 404 awareness without being corny about it
- **End-to-end app: backend + frontend + container + K8s** — ships, doesn't just demo
- **Defensive UI** — separates "what the model said" from "the raw evidence" so a compliance officer can verify

## Future enhancements

- Stream the LLM response (Server-Sent Events) for faster perceived response
- Replace mock data with real audit log adapter (S3 → SQS → backend)
- Add per-anomaly drill-down: click a finding to see the underlying event rows
- Schedule daily summaries via CronJob → email/Slack
- Replace canned response with a "demo" mode that randomly injects different anomalies, so reviewers see variety
