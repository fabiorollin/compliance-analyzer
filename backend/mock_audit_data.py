"""
Realistic mock audit log entries for a regulated trading firm.
Spans 7 days · ~250 events · includes login attempts, privileged actions,
database access, kubectl exec, ssh sessions, and a handful of anomalies
the LLM should be able to flag.
"""
from datetime import datetime, timedelta, timezone
import random


def _t(days_ago: float, hour: int = 14, minute: int = 0) -> str:
    """Helper: ISO timestamp N days before 'now' at given local time."""
    base = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return base.replace(hour=hour, minute=minute, second=random.randint(0, 59), microsecond=0).isoformat()


# Seed for reproducible mock data across runs
random.seed(42)

USERS = [
    {"id": "fabiorollin@acme.com",   "name": "Fabio Rollin",   "team": "platform-sre"},
    {"id": "sarah.chen@acme.com",    "name": "Sarah Chen",     "team": "trading-fx"},
    {"id": "marcus.webb@acme.com",   "name": "Marcus Webb",    "team": "trading-equities"},
    {"id": "priya.patel@acme.com",   "name": "Priya Patel",    "team": "trading-fixed-income"},
    {"id": "nina.schmidt@acme.com",  "name": "Nina Schmidt",   "team": "compliance"},
    {"id": "rachel.goldstein@acme.com","name": "Rachel Goldstein","team": "compliance"},
    {"id": "robert.mcgregor@acme.com","name": "Robert McGregor","team": "risk"},
    {"id": "ci-deploy-bot",          "name": "CI Deploy Bot",  "team": "automation"},
]

ACTIONS = {
    "login.success":   {"severity": "info",     "category": "authentication"},
    "login.failure":   {"severity": "warning",  "category": "authentication"},
    "kubectl.exec":    {"severity": "high",     "category": "privileged-access"},
    "ssh.session":     {"severity": "high",     "category": "privileged-access"},
    "db.query":        {"severity": "info",     "category": "data-access"},
    "db.elevated":     {"severity": "high",     "category": "data-access"},
    "role.assume":     {"severity": "warning",  "category": "authorization"},
    "secret.read":     {"severity": "high",     "category": "secrets"},
    "config.change":   {"severity": "warning",  "category": "configuration"},
    "voice.recording.access": {"severity": "high", "category": "compliance-data"},
}

RESOURCES = [
    "k8s/trading-namespace/trading-db-0",
    "k8s/trading-namespace/trading-contacts",
    "rds/aurora/contacts-prod",
    "ec2/i-03e519fa8f4fa4f41 (backup-server)",
    "s3/voice-recordings/2026/04/",
    "vault/secrets/db/contacts-readonly",
    "vault/secrets/aws/deploy-key",
    "k8s/monitoring/grafana",
]

IPS_NORMAL = ["10.0.45.12", "10.0.45.13", "10.0.45.14", "10.0.46.20", "10.0.46.21"]
IPS_SUSPICIOUS = ["185.220.101.45", "194.147.83.221"]  # known TOR exit nodes (mock)


def _user(team_filter: str = None) -> dict:
    if team_filter:
        candidates = [u for u in USERS if u["team"] == team_filter]
        return random.choice(candidates) if candidates else random.choice(USERS)
    return random.choice(USERS)


def _event(action: str, user: dict, resource: str = None, ip: str = None,
           reason: str = None, days_ago: float = 0, hour: int = 14, extra: dict = None) -> dict:
    meta = ACTIONS[action]
    e = {
        "timestamp": _t(days_ago, hour),
        "action": action,
        "severity": meta["severity"],
        "category": meta["category"],
        "user_id": user["id"],
        "user_name": user["name"],
        "user_team": user["team"],
        "source_ip": ip or random.choice(IPS_NORMAL),
        "user_agent": "tsh/18.7.4 macOS",
    }
    if resource: e["resource"] = resource
    if reason:   e["reason"] = reason
    if extra:    e.update(extra)
    return e


def generate_events() -> list[dict]:
    events = []

    # ----- Routine login activity (last 7 days, business hours) -----
    for d in range(7, 0, -1):
        for _ in range(random.randint(8, 14)):
            user = _user()
            hour = random.choice([9, 10, 11, 13, 14, 15, 16, 17])
            events.append(_event("login.success", user, days_ago=d, hour=hour))

    # ----- Routine database queries (compliance team reads regularly) -----
    for d in range(7, 0, -1):
        for _ in range(random.randint(5, 12)):
            user = _user("compliance" if random.random() > 0.5 else None)
            events.append(_event("db.query", user,
                resource=random.choice(["rds/aurora/contacts-prod"]),
                days_ago=d, hour=random.randint(9, 17)))

    # ----- Routine kubectl exec (sre team for ops work) -----
    for d in range(7, 0, -1):
        for _ in range(random.randint(2, 5)):
            user = _user("platform-sre")
            events.append(_event("kubectl.exec", user,
                resource=random.choice(["k8s/trading-namespace/trading-db-0",
                                        "k8s/trading-namespace/trading-contacts"]),
                reason=random.choice([
                    "investigating slow query · ticket TS-1842",
                    "checking pod logs for OOM · ticket TS-1851",
                    "manual cache invalidation · ticket TS-1859",
                ]),
                days_ago=d, hour=random.randint(10, 16)))

    # ----- CI deploy bot activity (automated, every weekday) -----
    bot = next(u for u in USERS if u["id"] == "ci-deploy-bot")
    for d in range(6, 0, -1):
        for _ in range(random.randint(3, 8)):
            events.append(_event("role.assume", bot,
                resource="aws/iam/github-actions-deployer",
                reason="github-actions/deploy run-id 4892731",
                days_ago=d, hour=random.randint(9, 18),
                ip="10.0.99.5"))

    # ----- ANOMALY 1: failed-login burst from suspicious IP, day 3 -----
    suspicious_user = next(u for u in USERS if u["id"] == "marcus.webb@acme.com")
    for i in range(7):
        events.append(_event("login.failure", suspicious_user,
            ip=IPS_SUSPICIOUS[0], days_ago=3, hour=2,
            extra={"failure_reason": "invalid_password",
                   "user_agent": "python-requests/2.31",
                   "attempt": i + 1}))

    # ----- ANOMALY 2: voice recording access outside business hours -----
    nina = next(u for u in USERS if u["id"] == "nina.schmidt@acme.com")
    events.append(_event("voice.recording.access", nina,
        resource="s3/voice-recordings/2026/04/2026-04-15_trader-007_call-892.wav",
        reason="MiFID II quarterly review · case CMP-2026-Q2-014",
        days_ago=2, hour=23,
        extra={"after_hours": True}))

    # ----- ANOMALY 3: privileged role assumed without ticket reference -----
    fabio = next(u for u in USERS if u["id"] == "fabiorollin@acme.com")
    events.append(_event("role.assume", fabio,
        resource="teleport/role/trading-support-elevated",
        reason="urgent investigation",
        days_ago=1, hour=15,
        extra={"role_assumed": "trading-support-elevated",
               "ticket_id": None}))

    # ----- ANOMALY 4: secret read from unusual IP -----
    events.append(_event("secret.read", fabio,
        resource="vault/secrets/db/contacts-readonly",
        ip=IPS_SUSPICIOUS[1],
        reason="recovery for failed deploy",
        days_ago=1, hour=22))

    # ----- Compliance team voice recording access (legitimate, daytime) -----
    rachel = next(u for u in USERS if u["id"] == "rachel.goldstein@acme.com")
    for d in range(7, 0, -1):
        if random.random() > 0.6:
            events.append(_event("voice.recording.access", rachel,
                resource=f"s3/voice-recordings/2026/04/2026-04-{20-d:02d}_trader-{random.randint(1,12):03d}_call-{random.randint(100,999)}.wav",
                reason="MiFID II quarterly review · case CMP-2026-Q2-014",
                days_ago=d, hour=random.randint(10, 16)))

    # Sort newest-first for display
    events.sort(key=lambda e: e["timestamp"], reverse=True)
    return events


# Pre-compute once at import (saves CPU on every API call)
EVENTS = generate_events()


def stats() -> dict:
    """Aggregate counts the LLM and dashboard both consume."""
    by_severity = {"info": 0, "warning": 0, "high": 0}
    by_category: dict[str, int] = {}
    unique_users = set()
    unique_ips = set()
    suspicious_ip_hits = 0

    for e in EVENTS:
        by_severity[e["severity"]] = by_severity.get(e["severity"], 0) + 1
        by_category[e["category"]] = by_category.get(e["category"], 0) + 1
        unique_users.add(e["user_id"])
        unique_ips.add(e["source_ip"])
        if e["source_ip"] in IPS_SUSPICIOUS:
            suspicious_ip_hits += 1

    return {
        "total_events": len(EVENTS),
        "by_severity": by_severity,
        "by_category": by_category,
        "unique_users": len(unique_users),
        "unique_ips": len(unique_ips),
        "suspicious_ip_hits": suspicious_ip_hits,
    }
