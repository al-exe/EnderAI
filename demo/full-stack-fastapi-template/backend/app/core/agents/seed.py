"""Manual demo seed helpers for TF-198.

These functions are intentionally not imported from app startup or migrations.
Run them only via the one-shot scripts in ``app.scripts`` when preparing the
Taskforce demo account.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlmodel import Session, col, select

from app.core.security import get_password_hash
from app.core.v2_documents import ensure_v2_documents_demo_seed
from app.models import (
    METRICS_EVENT_DOCUMENT_CONSULTED,
    METRICS_EVENT_DOCUMENT_CREATED,
    METRICS_EVENT_DOCUMENT_REUSED,
    METRICS_EVENT_TOKENS_CONSUMED,
    METRICS_EVENT_TOKENS_SAVED_CACHE,
    METRICS_EVENT_TOKENS_SAVED_REUSE,
    METRICS_EVENT_TOKENS_SAVED_SUMMARY_ONLY,
    AgentSpecialist,
    AgentSpecialistDocumentLink,
    MetricsEvent,
    Organization,
    TaskforceSessionArchive,
    TaskforceSessionEvent,
    User,
    V2Document,
)

MODEL_ID = "claude-opus-4-7"

# $/token rates for seeded usd_amount fields. Opus input uses the $15/MTok
# offset rate from the metrics math writeup (not the older list-price row).
_OPUS_INPUT_RATE = Decimal("0.000015")
_OPUS_OUTPUT_RATE = Decimal("0.000075")
_HAIKU_INPUT_RATE = Decimal("0.000001")
_HAIKU_OUTPUT_RATE = Decimal("0.000005")
_SONNET_INPUT_RATE = Decimal("0.000003")
_SONNET_OUTPUT_RATE = Decimal("0.000015")
_GPT5_INPUT_RATE = Decimal("0.0000025")
_GPT5_OUTPUT_RATE = Decimal("0.00001")

_RATES_BY_MODEL: dict[str, tuple[Decimal, Decimal]] = {
    "claude-opus-4-7": (_OPUS_INPUT_RATE, _OPUS_OUTPUT_RATE),
    "claude-haiku-4-7": (_HAIKU_INPUT_RATE, _HAIKU_OUTPUT_RATE),
    "claude-sonnet-4-7": (_SONNET_INPUT_RATE, _SONNET_OUTPUT_RATE),
    "gpt-5": (_GPT5_INPUT_RATE, _GPT5_OUTPUT_RATE),
}

# --- Demo metrics dashboard targets (7d window, prior 7d for deltas) --------
# See docs/taskforce-backend-architecture-overview.md §Discovery And Rediscovery.

_TOKENS_SAVED_7D = 847_200
_TOKENS_SAVED_PREV_7D = 612_100
_SAVED_CACHE_7D = 278_300
_SAVED_SUMMARY_7D = 468_900
_SAVED_REUSE_7D = 100_000
_AVOIDED_REDISCOVERY_7D = 1_410_000
_AVOIDED_REDISCOVERY_PREV_7D = 980_200
_REUSED_BEGIN_7D = 12
_CREATED_BEGIN_7D = 16
_REUSED_BEGIN_PREV_7D = 9
_CREATED_BEGIN_PREV_7D = 15
_DAILY_SAVED_7D = (62_000, 84_000, 118_000, 96_000, 174_000, 145_000, 105_000, 63_200)
_CONSUMED_BY_MODEL_7D: tuple[tuple[str, int, Decimal], ...] = (
    ("claude-opus-4-7", 128_400, Decimal("3.25")),
    ("claude-haiku-4-7", 163_800, Decimal("0.37")),
    ("claude-sonnet-4-7", 20_200, Decimal("0.19")),
)
_CONSUMED_BY_MODEL_PREV_7D: tuple[tuple[str, int, Decimal], ...] = (
    ("claude-opus-4-7", 96_200, Decimal("2.44")),
    ("claude-haiku-4-7", 122_900, Decimal("0.28")),
    ("claude-sonnet-4-7", 15_700, Decimal("0.14")),
)

_NIA_BEGIN_REUSE_PROMPTS = (
    "Reuse an existing V2 document on begin.",
    "Patch the existing playbook instead of forking it.",
    "Begin from the matched doc — same incident, same repo.",
)
_NIA_BEGIN_CREATE_PROMPTS = (
    "Create a fresh V2 document on begin.",
    "Spin up a new doc — the matched one is too divergent.",
    "Begin a new document; reuse score sat under threshold.",
)
_VEGA_DAILY_CONSULT_PROMPTS = (
    "Pull session savings prior work into today's metrics review.",
    "Reconcile this discover call's saved-tokens against the rollup.",
    "Find the pricing snapshot that anchored last run's net savings.",
    "Surface prior consults that explain this dashboard delta.",
)
_MIRA_PREV_FOLLOWUP_PROMPTS = (
    "Follow up on a retrieval drift case we flagged last week.",
    "Re-check the citation anchors from last week's indexer touch.",
    "Confirm the pgvector ACL fix landed without regressing search.",
    "Review last week's embedding drift sweep findings.",
)
_VEGA_CONSUMED_PROMPTS_7D = (
    "Reconcile this week's model-consumed tokens against billing.",
    "Audit harness token consumption by model for the demo dashboard.",
    "Match summarizer model spend to the consumed-by-model table.",
)
_VEGA_CONSUMED_PROMPTS_PREV_7D = (
    "Reconcile last week's model-consumed tokens against billing.",
    "Audit prior-week harness consumption by model.",
    "Match prior-week summarizer spend to the rollup.",
)

DOCUMENT_SLUG_TITLES = {
    "stripe-webhook-idempotency-strategy": "Stripe webhook idempotency strategy",
    "debugging-stripe-webhook-flakes": (
        "Debugging Stripe webhook retries and double-fire fulfillment"
    ),
    "stripe-plan-upgrade-regression-coverage": (
        "Stripe plan upgrade webhook retries — regression test pattern"
    ),
    "search-indexer-drift-sweep-design": "Search indexer drift-sweep design",
    "pgvector-acl-retrieval-gotchas": "pgvector retrieval and ACL gotchas",
    "citation-anchor-fanout-playbook": "Citation anchor fanout playbook",
    "claude-code-taskforce-hook-setup": "Claude Code Taskforce hook setup",
    "hosted-mcp-session-lifecycle": "Hosted MCP session lifecycle",
    "agent-credential-rotation-playbook": "Agent credential rotation playbook",
    "taskforce-session-savings-math": "Taskforce session savings math",
    "metrics-event-rollup-architecture": "Metrics event rollup architecture",
    "demo-metrics-page-session-filter": "Demo metrics page session filter",
    "evidence-anchor-authoring-guide": "Evidence anchor authoring guide",
    "referenced-by-update-policy": "Referenced-by update policy",
    "document-reuse-vs-create-playbook": "Document reuse vs create playbook",
    "webhook-signature-clock-skew": "Webhook signature clock skew",
    "taskforce-discover-timeout-budget": "Taskforce discover timeout budget",
    "observe-structured-payload-shortcut": "Observe structured payload shortcut",
    "metrics-pricing-snapshot-semantics": "Metrics pricing snapshot semantics",
    "mcp-bearer-session-binding": "MCP bearer session binding",
    "v2-document-token-count-refresh": "V2 document token count refresh",
    "search-byok-vs-managed-embeddings": "Search BYOK vs managed embeddings",
    "stripe-checkout-metadata-contract": "Stripe checkout metadata contract",
}


SEEDED_SPECIALISTS: list[dict[str, Any]] = [
    {
        "slug": "jensen",
        "name": "Jensen",
        "role": "Billing Reliability Profile",
        "short_description": (
            "Stripe webhooks, subscriptions, retries, and double-charge prevention."
        ),
        "description": (
            "Jensen helps debug Stripe billing incidents, especially duplicate "
            "webhook fulfillment, plan upgrades, idempotency boundaries, and "
            "customer-visible charge regressions."
        ),
        "domain_tags": ["Stripe", "Billing", "Webhooks"],
        "routing_triggers": [
            "stripe",
            "billing",
            "webhook",
            "subscription",
            "plan upgrade",
            "double charge",
            "duplicate invoice",
            "idempotency",
            "customer.subscription.updated",
            "invoice.payment_succeeded",
        ],
        "negative_triggers": [],
        "instructions": [
            "Start with route-boundary idempotency before handler internals.",
            "Check whether duplicate events short-circuit before fulfillment.",
            "Separate Stripe test-mode and live-mode evidence.",
            "Ask for side-effect assertions, not only HTTP 200 replay tests.",
            "Prefer pinned Stripe docs before broader billing docs.",
        ],
    },
    {
        "slug": "mira",
        "name": "Mira",
        "role": "Search Retrieval Profile",
        "short_description": (
            "Search indexing, embeddings, pgvector retrieval, ACLs, and citations."
        ),
        "description": (
            "Mira helps debug V2 document search, embedding drift, retrieval "
            "ACLs, chunk fanout, and citation anchors."
        ),
        "domain_tags": ["Search", "Embeddings", "Retrieval"],
        "routing_triggers": [
            "search",
            "retrieval",
            "embedding",
            "pgvector",
            "citation",
            "indexing",
            "source_item_embedding",
            "vector",
        ],
        "negative_triggers": ["billing webhook", "stripe charge"],
        "instructions": [
            "Confirm indexing drift before changing retrieval scoring.",
            "Check document ACL filters and embedding ACL denormalization.",
            "Keep citation hrefs pointed at canonical evidence anchors.",
            "Use source_item_embedding rows to debug missing chunks.",
            "Avoid re-embedding when an ACL-only fix is sufficient.",
        ],
    },
    {
        "slug": "orin",
        "name": "Orin",
        "role": "Agent Integration Profile",
        "short_description": (
            "MCP, Claude Code hooks, agent credentials, and session lifecycle."
        ),
        "description": (
            "Orin helps connect agents to Taskforce through hooks, hosted MCP, "
            "credential validation, session_start, and session_observe flows."
        ),
        "domain_tags": ["MCP", "Hooks", "Agent Auth"],
        "routing_triggers": [
            "mcp",
            "claude code",
            "hook",
            "userpromptsubmit",
            "posttooluse",
            "stop hook",
            "agent credential",
            "bearer",
            "session_start",
            "session_observe",
        ],
        "negative_triggers": ["stripe invoice", "metrics dashboard"],
        "instructions": [
            "Validate token kind and credential version before transport bugs.",
            "Keep UserPromptSubmit synchronous paths fast and timeout-bound.",
            "Separate hook failures from backend observe failures.",
            "Check Mcp-Session-Id binding when hosted MCP calls go missing.",
            "Prefer explicit lifecycle logs over silent hook retries.",
        ],
    },
    {
        "slug": "vega",
        "name": "Vega",
        "role": "Metrics Economics Profile",
        "short_description": (
            "Token savings, pricing snapshots, rollups, and session metrics."
        ),
        "description": (
            "Vega helps explain Taskforce savings math, avoided rediscovery "
            "tokens, model pricing snapshots, and metrics dashboard rollups."
        ),
        "domain_tags": ["Metrics", "Savings", "Pricing"],
        "routing_triggers": [
            "metrics",
            "savings",
            "tokens saved",
            "avoided rediscovery",
            "pricing",
            "model_pricing",
            "rollup",
            "session_savings",
            "dashboard",
        ],
        "negative_triggers": ["stripe webhook replay", "mcp token"],
        "instructions": [
            "Tie every savings figure back to consulted documents.",
            "Use pricing snapshots effective at event write time.",
            "Keep demo and live metrics isolated by is_demo.",
            "Explain gross, consult cost, and net saved tokens separately.",
            "Prefer session-scoped metrics when debugging demo numbers.",
        ],
    },
    {
        "slug": "nia",
        "name": "Nia",
        "role": "Knowledge Steward Profile",
        "short_description": (
            "Document quality, evidence anchors, referenced-by rows, and reuse."
        ),
        "description": (
            "Nia helps decide when to reuse or create Taskforce documents, how "
            "to author evidence anchors, and how to close the loop after reuse."
        ),
        "domain_tags": ["Knowledge", "Documents", "Evidence"],
        "routing_triggers": [
            "document",
            "knowledge",
            "anchor",
            "evidence",
            "referenced by",
            "summary",
            "decision record",
            "reusable context",
            "doc patch",
        ],
        "negative_triggers": ["stripe webhook", "pgvector index"],
        "instructions": [
            "Prefer patching existing docs when repo, files, and intent align.",
            "Use stable evidence anchors that describe click targets.",
            "Separate decisions, incidents, gotchas, and verification steps.",
            "Add referenced-by rows only for material reuse.",
            "Create a new document when conflicts make reuse misleading.",
        ],
    },
]

SPECIALIST_DOCUMENT_LINKS: dict[str, list[tuple[str, str, str]]] = {
    "jensen": [
        (
            "stripe-webhook-idempotency-strategy",
            "decision-wal-table",
            "Route-boundary idempotency decision record.",
        ),
        (
            "debugging-stripe-webhook-flakes",
            "repro-with-stripe-cli",
            "Operational playbook for webhook retries.",
        ),
        (
            "stripe-plan-upgrade-regression-coverage",
            "targeted-regression-test",
            "Regression pattern for plan-upgrade duplicate delivery.",
        ),
    ],
    "mira": [
        (
            "search-indexer-drift-sweep-design",
            "drift-sweep-loop",
            "Indexer drift detection design.",
        ),
        (
            "pgvector-acl-retrieval-gotchas",
            "acl-double-enforcement",
            "ACL-filtered retrieval debugging.",
        ),
        (
            "citation-anchor-fanout-playbook",
            "long-section-anchor-fanout",
            "Citation anchor fanout policy.",
        ),
    ],
    "orin": [
        (
            "claude-code-taskforce-hook-setup",
            "userpromptsubmit-flow",
            "Claude Code hook setup flow.",
        ),
        (
            "hosted-mcp-session-lifecycle",
            "streamable-http-session-map",
            "Hosted MCP session binding.",
        ),
        (
            "agent-credential-rotation-playbook",
            "revoke-rotate-debug",
            "Agent credential rotation checklist.",
        ),
    ],
    "vega": [
        (
            "taskforce-session-savings-math",
            "rediscovery-minus-consult",
            "Session savings formula.",
        ),
        (
            "metrics-event-rollup-architecture",
            "pricing-snapshot-at-write",
            "Metrics event and pricing architecture.",
        ),
        (
            "demo-metrics-page-session-filter",
            "session-id-query-param",
            "Session-scoped metrics demo link.",
        ),
    ],
    "nia": [
        (
            "evidence-anchor-authoring-guide",
            "anchor-naming-rules",
            "Evidence anchor naming rules.",
        ),
        (
            "referenced-by-update-policy",
            "close-the-loop",
            "Referenced-by update policy.",
        ),
        (
            "document-reuse-vs-create-playbook",
            "reuse-decision-criteria",
            "Reuse-vs-create decision criteria.",
        ),
        (
            "v2-document-token-count-refresh",
            "refresh-on-edit",
            "Token-count refresh policy for edited docs.",
        ),
    ],
}


@dataclass(frozen=True)
class AgentSeedResult:
    specialists_created: int
    documents_created: bool
    links_created: int


@dataclass(frozen=True)
class MetricsSeedResult:
    sessions_created: int
    events_created: int


EMPTY_CELL_ORGANIZATION_NAME = "Acme"
EMPTY_CELL_ALICE_EMAIL = "alice@acme.example"
EMPTY_CELL_BOB_EMAIL = "bob@acme.example"
EMPTY_CELL_DEFAULT_PASSWORD = "Taskforce123!"
EMPTY_CELL_SPECIALIST_SLUG = "payments"
EMPTY_CELL_ALICE_DOC_TITLE = "Stripe refund webhook idempotency guardrail"
EMPTY_CELL_ALICE_PROMPT = (
    "Codex: add idempotency to Stripe refund webhook handling before issuing refunds."
)
EMPTY_CELL_BOB_PROMPT = (
    "Claude Code: handle Stripe refund webhook retries with durable event id "
    "idempotency and prevent duplicate refunds."
)

EMPTY_CELL_PAYMENTS_SPECIALIST: dict[str, Any] = {
    "slug": EMPTY_CELL_SPECIALIST_SLUG,
    "name": "Payments",
    "role": "Payments Reliability Specialist",
    "short_description": "Stripe refunds, webhooks, event-id dedupe, and idempotency.",
    "description": (
        "Routes payment reliability work to prior Stripe webhook decisions, "
        "especially refund retries, duplicate delivery, idempotency keys, and "
        "event-id persistence before side effects."
    ),
    "domain_tags": ["Stripe", "Payments", "Webhooks"],
    "routing_triggers": [
        "stripe",
        "refund",
        "webhook",
        "idempotency",
        "event id",
        "duplicate",
    ],
    "negative_triggers": ["pricing page copy", "non-stripe payment provider"],
    "instructions": [
        "Check event-id persistence before refund side effects.",
        "Prefer durable database dedupe over process-local locks.",
        "Verify retry tests assert one refund for duplicate webhook delivery.",
    ],
}


@dataclass(frozen=True)
class EmptyCellScenarioSeedResult:
    organization: Organization
    alice: User
    bob: User
    specialist: AgentSpecialist
    organization_created: bool
    users_created: int
    specialist_created: bool


def _get_or_create_empty_cell_org(
    session: Session,
    *,
    name: str = EMPTY_CELL_ORGANIZATION_NAME,
) -> tuple[Organization, bool]:
    organization = session.exec(
        select(Organization).where(Organization.name == name)
    ).first()
    if organization is not None:
        return organization, False

    organization = Organization(name=name)
    session.add(organization)
    session.flush()
    return organization, True


def _get_or_create_empty_cell_user(
    session: Session,
    *,
    email: str,
    full_name: str,
    organization: Organization,
    organization_role: str,
    password: str,
) -> tuple[User, bool]:
    user = session.exec(select(User).where(User.email == email)).first()
    created = user is None
    if user is None:
        user = User(email=email)
        session.add(user)

    user.full_name = full_name
    user.organization_id = organization.id
    user.organization_role = organization_role
    user.is_active = True
    user.v2 = True
    user.hashed_password = get_password_hash(password)
    session.flush()
    return user, created


def seed_empty_cell_proof_accounts(
    session: Session,
    *,
    organization_name: str = EMPTY_CELL_ORGANIZATION_NAME,
    alice_email: str = EMPTY_CELL_ALICE_EMAIL,
    bob_email: str = EMPTY_CELL_BOB_EMAIL,
    password: str = EMPTY_CELL_DEFAULT_PASSWORD,
) -> EmptyCellScenarioSeedResult:
    """Seed the non-demo Acme/Alice/Bob + Payments specialist fixture.

    This intentionally does not create the proof document or ledger event.
    The one-shot scenario script creates Alice's document through the real
    observe path, then lets Bob's real session/start emit the consult event.
    """

    organization, organization_created = _get_or_create_empty_cell_org(
        session, name=organization_name
    )
    alice, alice_created = _get_or_create_empty_cell_user(
        session,
        email=alice_email,
        full_name="Alice Acme",
        organization=organization,
        organization_role="admin",
        password=password,
    )
    bob, bob_created = _get_or_create_empty_cell_user(
        session,
        email=bob_email,
        full_name="Bob Acme",
        organization=organization,
        organization_role="member",
        password=password,
    )

    specialist_payload = EMPTY_CELL_PAYMENTS_SPECIALIST
    specialist = session.exec(
        select(AgentSpecialist).where(
            AgentSpecialist.slug == specialist_payload["slug"]
        )
    ).first()
    specialist_created = specialist is None
    if specialist is None:
        specialist = AgentSpecialist(slug=specialist_payload["slug"])
        session.add(specialist)

    specialist.owner_id = alice.id
    specialist.organization_id = organization.id
    specialist.name = specialist_payload["name"]
    specialist.role = specialist_payload["role"]
    specialist.short_description = specialist_payload["short_description"]
    specialist.description = specialist_payload["description"]
    specialist.status = "active"
    specialist.visibility = "organization"
    specialist.domain_tags = list(specialist_payload["domain_tags"])
    specialist.routing_triggers = list(specialist_payload["routing_triggers"])
    specialist.negative_triggers = list(specialist_payload["negative_triggers"])
    specialist.instructions = list(specialist_payload["instructions"])
    specialist.created_from = "seeded"
    specialist.is_demo = False
    session.flush()

    return EmptyCellScenarioSeedResult(
        organization=organization,
        alice=alice,
        bob=bob,
        specialist=specialist,
        organization_created=organization_created,
        users_created=int(alice_created) + int(bob_created),
        specialist_created=specialist_created,
    )


def link_empty_cell_payments_specialist(
    session: Session,
    *,
    specialist: AgentSpecialist,
    document: V2Document,
) -> AgentSpecialistDocumentLink:
    """Pin Alice's real proof document to the Payments specialist."""

    link = session.exec(
        select(AgentSpecialistDocumentLink)
        .where(AgentSpecialistDocumentLink.specialist_id == specialist.id)
        .where(AgentSpecialistDocumentLink.document_id == document.id)
    ).first()
    if link is None:
        link = AgentSpecialistDocumentLink(
            specialist_id=specialist.id,
            document_id=document.id,
        )
        session.add(link)

    link.anchor_id = "stripe-event-idempotency"
    link.reason = "Alice's Codex-produced Stripe refund webhook idempotency decision."
    link.weight = 1.0
    link.is_pinned = True
    session.flush()
    return link


def _document_by_slug(session: Session, user: User) -> dict[str, V2Document]:
    docs = session.exec(
        select(V2Document)
        .where(V2Document.owner_id == user.id)
        .where(col(V2Document.is_demo).is_(True))
    ).all()
    by_title = {doc.title: doc for doc in docs}
    return {
        slug: by_title[title]
        for slug, title in DOCUMENT_SLUG_TITLES.items()
        if title in by_title
    }


def _delete_existing_seeded_specialists(session: Session) -> None:
    existing = list(
        session.exec(
            select(AgentSpecialist)
            .where(AgentSpecialist.created_from == "seeded")
            .where(col(AgentSpecialist.is_demo).is_(True))
        ).all()
    )
    if not existing:
        return

    specialist_ids = [specialist.id for specialist in existing]
    links = session.exec(
        select(AgentSpecialistDocumentLink).where(
            col(AgentSpecialistDocumentLink.specialist_id).in_(specialist_ids)
        )
    ).all()
    for link in links:
        session.delete(link)
    session.flush()
    for specialist in existing:
        session.delete(specialist)
    session.flush()


def seed_agents(session: Session, user: User) -> AgentSeedResult:
    """Seed five demo specialists and their linked V2 knowledge for ``user``."""

    documents_created = ensure_v2_documents_demo_seed(session, user)
    session.flush()

    _delete_existing_seeded_specialists(session)

    specialists_by_slug: dict[str, AgentSpecialist] = {}
    for payload in SEEDED_SPECIALISTS:
        specialist = AgentSpecialist(
            owner_id=user.id,
            organization_id=None,
            slug=payload["slug"],
            name=payload["name"],
            role=payload["role"],
            short_description=payload["short_description"],
            description=payload["description"],
            status="active",
            visibility="demo",
            domain_tags=list(payload["domain_tags"]),
            routing_triggers=list(payload["routing_triggers"]),
            negative_triggers=list(payload["negative_triggers"]),
            instructions=list(payload["instructions"]),
            created_from="seeded",
            is_demo=True,
        )
        session.add(specialist)
        specialists_by_slug[payload["slug"]] = specialist
    session.flush()

    docs_by_slug = _document_by_slug(session, user)
    links_created = 0
    for specialist_slug, links in SPECIALIST_DOCUMENT_LINKS.items():
        specialist = specialists_by_slug[specialist_slug]
        for index, (doc_slug, anchor_id, reason) in enumerate(links):
            document = docs_by_slug.get(doc_slug)
            if document is None:
                continue
            session.add(
                AgentSpecialistDocumentLink(
                    specialist_id=specialist.id,
                    document_id=document.id,
                    anchor_id=anchor_id,
                    reason=reason,
                    weight=1.0 - (index * 0.05),
                    is_pinned=True,
                )
            )
            links_created += 1

    return AgentSeedResult(
        specialists_created=len(specialists_by_slug),
        documents_created=documents_created,
        links_created=links_created,
    )


def _event_dt(days_ago: int, hour: int) -> datetime:
    return datetime.now(timezone.utc).replace(
        hour=hour, minute=0, second=0, microsecond=0
    ) - timedelta(days=days_ago)


ALEX_DEMO_INVOCATIONS: list[dict[str, Any]] = [
    {
        "specialist_slug": "jensen",
        "documents": [
            "stripe-webhook-idempotency-strategy",
            "debugging-stripe-webhook-flakes",
            "stripe-plan-upgrade-regression-coverage",
        ],
        "prompt": (
            "Stripe is double-charging some users on plan upgrade — looks "
            "like webhook retries are fulfilled twice."
        ),
        "summary": "Routed to Jensen and reused Stripe idempotency docs.",
        "repo": "al-exe/Taskforce",
        "branch": "demo/stripe-double-charge",
        "tokens": 18400,
        "days_ago": 1,
    },
    {
        "specialist_slug": "jensen",
        "documents": [
            "stripe-webhook-idempotency-strategy",
            "debugging-stripe-webhook-flakes",
        ],
        "prompt": "Replay a Stripe webhook and prove duplicate delivery short-circuits.",
        "summary": "Checked WAL ordering and replay diagnostics.",
        "repo": "al-exe/Taskforce",
        "branch": "fix/stripe-webhook-replay",
        "tokens": 12600,
        "days_ago": 9,
    },
    {
        "specialist_slug": "jensen",
        "documents": [
            "stripe-plan-upgrade-regression-coverage",
            "stripe-webhook-idempotency-strategy",
        ],
        "prompt": "Add the plan-upgrade regression assertion for duplicate webhook delivery.",
        "summary": "Focused the test on downstream side effects.",
        "repo": "al-exe/Taskforce",
        "branch": "test/plan-upgrade-retry",
        "tokens": 9600,
        "days_ago": 27,
    },
    {
        "specialist_slug": "mira",
        "documents": [
            "search-indexer-drift-sweep-design",
            "pgvector-acl-retrieval-gotchas",
        ],
        "prompt": "Search misses updated V2 docs after a details edit.",
        "summary": "Traced stale index markers and ACL-filtered retrieval.",
        "repo": "al-exe/Taskforce",
        "branch": "fix/search-index-drift",
        "tokens": 11800,
        "days_ago": 4,
    },
    {
        "specialist_slug": "mira",
        "documents": [
            "citation-anchor-fanout-playbook",
            "search-indexer-drift-sweep-design",
        ],
        "prompt": "Citation links land on chunk ids instead of document anchors.",
        "summary": "Mapped fanout chunks back to canonical anchors.",
        "repo": "al-exe/Taskforce",
        "branch": "fix/citation-anchors",
        "tokens": 8700,
        "days_ago": 33,
    },
    {
        "specialist_slug": "orin",
        "documents": [
            "claude-code-taskforce-hook-setup",
            "hosted-mcp-session-lifecycle",
        ],
        "prompt": "Claude Code hook discovery works locally but hosted MCP drops observe.",
        "summary": "Separated hook auth from MCP session binding.",
        "repo": "al-exe/Taskforce",
        "branch": "debug/mcp-observe",
        "tokens": 13600,
        "days_ago": 6,
    },
    {
        "specialist_slug": "orin",
        "documents": [
            "agent-credential-rotation-playbook",
            "hosted-mcp-session-lifecycle",
        ],
        "prompt": "Rotated agent token still validates from an old shell.",
        "summary": "Checked credential version and stale local config.",
        "repo": "al-exe/Taskforce",
        "branch": "fix/agent-token-rotation",
        "tokens": 15400,
        "days_ago": 38,
    },
    {
        "specialist_slug": "vega",
        "documents": [
            "taskforce-session-savings-math",
            "metrics-event-rollup-architecture",
        ],
        "prompt": "Explain why session savings differs from the metrics dashboard.",
        "summary": "Matched session net savings to event rollups.",
        "repo": "al-exe/Taskforce",
        "branch": "fix/session-savings",
        "tokens": 9400,
        "days_ago": 12,
    },
    {
        "specialist_slug": "vega",
        "documents": [
            "demo-metrics-page-session-filter",
            "taskforce-session-savings-math",
        ],
        "prompt": "Make the demo savings link open a session-scoped metrics view.",
        "summary": "Used the session_id query param contract.",
        "repo": "al-exe/Taskforce-frontend",
        "branch": "feature/session-metrics-filter",
        "tokens": 11200,
        "days_ago": 24,
    },
    {
        "specialist_slug": "nia",
        "documents": ["evidence-anchor-authoring-guide", "referenced-by-update-policy"],
        "prompt": "Patch referenced-by entries into docs used by an agent session.",
        "summary": "Used stable anchors and closed the reuse loop.",
        "repo": "al-exe/Taskforce",
        "branch": "feature/reference-endpoint",
        "tokens": 14600,
        "days_ago": 16,
    },
    {
        "specialist_slug": "nia",
        "documents": [
            "document-reuse-vs-create-playbook",
            "evidence-anchor-authoring-guide",
        ],
        "prompt": "Decide whether this follow-up should patch an old doc or create a new one.",
        "summary": "Applied reuse criteria and avoided a misleading patch.",
        "repo": "al-exe/Taskforce",
        "branch": "docs/reuse-policy",
        "tokens": 12100,
        "days_ago": 31,
    },
    {
        "specialist_slug": "nia",
        "documents": [
            "evidence-anchor-authoring-guide",
            "referenced-by-update-policy",
        ],
        "prompt": (
            "Two engineers wrote near-duplicate docs on the same incident "
            "last week — patch one, archive the other, or leave both?"
        ),
        "summary": "Archived the older fragment and patched the canonical doc.",
        "repo": "al-exe/Taskforce",
        "branch": "docs/incident-doc-dedupe",
        "tokens": 13800,
        "days_ago": 2,
    },
    {
        "specialist_slug": "nia",
        "documents": ["evidence-anchor-authoring-guide"],
        "prompt": (
            "Anchor slugs in the new MCP doc keep getting auto-renamed when "
            "sections move — what's the rule?"
        ),
        "summary": "Pinned anchor names to click-target nouns, not section headers.",
        "repo": "al-exe/Taskforce",
        "branch": "docs/anchor-stability",
        "tokens": 7800,
        "days_ago": 7,
    },
    {
        "specialist_slug": "nia",
        "documents": [
            "referenced-by-update-policy",
            "document-reuse-vs-create-playbook",
        ],
        "prompt": (
            "Should every /tf session that touches a doc add a referenced-by "
            "row, even if the agent only skimmed the preview?"
        ),
        "summary": "Restricted referenced-by writes to material reuse, not preview-only touches.",
        "repo": "al-exe/Taskforce",
        "branch": "fix/referenced-by-threshold",
        "tokens": 9400,
        "days_ago": 22,
    },
    {
        "specialist_slug": "mira",
        "documents": [
            "pgvector-acl-retrieval-gotchas",
            "citation-anchor-fanout-playbook",
        ],
        "prompt": "Debug why demo search returns live docs in one retrieval path.",
        "summary": "Confirmed demo/live isolation across retrieval filters.",
        "repo": "al-exe/Taskforce",
        "branch": "fix/demo-search-isolation",
        "tokens": 10300,
        "days_ago": 41,
    },
]


# --- Ledger transcript content (TF-208) ------------------------------------
# The metrics seeder above materializes ``metrics_event`` rows, which is enough
# for the dashboards but leaves the Ledger *detail* view empty: harness shows
# "Unknown", token/message/command/edit counts are 0, and the transcript panel
# renders "Transcript archive is not available for this older session." The
# ledger detail reads from ``taskforce_session_archive`` (provenance + counts)
# and ``taskforce_session_event`` (the transcript). The content below lets the
# seeder write a rich, domain-coherent archive + transcript per session so a
# demo click lands on a full, readable session.

_SPECIALIST_NAMES: dict[str, str] = {
    spec["slug"]: spec["name"] for spec in SEEDED_SPECIALISTS
}

# Rotated across seeded sessions so the harness filter (Claude Code / Codex /
# Cursor) has representative traffic. Values must match KNOWN_LEDGER_CLIENTS so
# the frontend renders a real label instead of "Other".
_HARNESS_ROTATION: tuple[str, ...] = ("claude-code", "codex", "cursor")
_HARNESS_VERSIONS: dict[str, str] = {
    "claude-code": "1.0.44",
    "codex": "0.31.0",
    "cursor": "0.45.2",
}
_HARNESS_MODELS: dict[str, str] = {
    "claude-code": "claude-opus-4-7",
    "codex": "gpt-5",
    "cursor": "claude-sonnet-4-7",
}


@dataclass(frozen=True)
class _Cmd:
    cmd: str
    output: str
    exit_code: int = 0


@dataclass(frozen=True)
class _Edit:
    file: str
    added: int
    removed: int


# Per-specialist building blocks. Each session draws a couple of commands, one
# or two edits, and a closing reply line from its specialist's bank so the
# transcript reads like real domain work rather than lorem filler.
_SESSION_CONTENT_BANK: dict[str, dict[str, Any]] = {
    "jensen": {
        "opening": (
            "On it. Pulling the Stripe billing playbooks before touching the "
            "handler — duplicate fulfillment almost always lives at the route "
            "boundary, not inside the handler."
        ),
        "commands": [
            _Cmd(
                "stripe listen --forward-to localhost:8000/api/v1/stripe/webhook",
                "Ready! Your webhook signing secret is whsec_… (^C to quit)\n"
                "2026-06-28 10:29:04  --> invoice.payment_succeeded [evt_1Pk…]\n"
                "2026-06-28 10:29:04  --> invoice.payment_succeeded [evt_1Pk…]  (retry)",
            ),
            _Cmd(
                'rg -n "idempotency_key" app/api/routes/stripe_webhooks.py',
                "41:    key = event.request.idempotency_key or event.id\n"
                "58:    if already_fulfilled(session, key):\n"
                "59:        return Response(status_code=200)",
            ),
            _Cmd(
                "pytest tests/billing/test_webhook_idempotency.py -q",
                "........                                              [100%]\n"
                "8 passed in 3.42s",
            ),
            _Cmd(
                "stripe trigger invoice.payment_succeeded",
                "Setting up fixture for: invoice\nTrigger succeeded! "
                "Check dashboard for evt_1Pk…",
            ),
        ],
        "edits": [
            _Edit("app/api/routes/stripe_webhooks.py", 27, 6),
            _Edit("app/core/billing/idempotency.py", 19, 3),
            _Edit("tests/billing/test_webhook_idempotency.py", 44, 0),
        ],
        "closing": (
            "The second delivery now short-circuits on the idempotency key "
            "before fulfillment runs, and the regression test asserts the "
            "downstream credit is granted exactly once."
        ),
    },
    "mira": {
        "opening": (
            "Looking at this as a retrieval problem first. Before re-scoring or "
            "re-embedding I want to confirm whether the index is simply stale "
            "after the details edit."
        ),
        "commands": [
            _Cmd(
                'rg -n "source_item_embedding" app/core/search/retrieval.py',
                "22:    .join(SourceItemEmbedding, ...)\n"
                "88:    # ACL filter applied AFTER vector search — see gotchas doc",
            ),
            _Cmd(
                "uv run python -m app.scripts.reindex_documents --demo --dry-run",
                "scanned 214 documents · 6 stale (index_marker < updated_at)\n"
                "would re-embed 6 · dry-run, no writes",
            ),
            _Cmd(
                "pytest tests/search/test_retrieval_acl.py -q",
                "......                                                [100%]\n"
                "6 passed in 2.11s",
            ),
        ],
        "edits": [
            _Edit("app/core/search/retrieval.py", 14, 4),
            _Edit("app/core/search/indexer.py", 21, 5),
        ],
        "closing": (
            "Root cause was a stale index marker, not scoring — the ACL filter "
            "was already correct. Re-embedding the 6 drifted docs restores the "
            "updated sections without touching retrieval ranking."
        ),
    },
    "orin": {
        "opening": (
            "Splitting this into two independent failure domains: hook auth on "
            "the client side and the hosted-MCP session binding on the server "
            "side. Observe drops are almost always the second one."
        ),
        "commands": [
            _Cmd(
                'curl -sS -H "Authorization: Bearer $TF_TOKEN" '
                '"$BACKEND/api/v1/v2/taskforce/observe" -d @observe.json',
                '{"detail":"Mcp-Session-Id header missing"}',
                exit_code=22,
            ),
            _Cmd(
                "codex mcp get taskforce",
                "taskforce  https://mcp.taskforce.tools/v1/mcp  (connected)\n"
                "  session: bound  ·  last observe: 3s ago",
            ),
            _Cmd(
                "jq '.hooks.PostToolUse' ~/.claude/settings.json",
                '[{"matcher":"*","hooks":[{"command":".claude/hooks/observe.sh"}]}]',
            ),
        ],
        "edits": [
            _Edit(".claude/hooks/observe.sh", 12, 3),
            _Edit("app/api/routes/taskforce.py", 9, 2),
        ],
        "closing": (
            "The hook auth was fine — observe was dropping because the hosted "
            "MCP session id wasn't threaded onto the retry path. Binding it on "
            "the outbox retry closes the gap."
        ),
    },
    "vega": {
        "opening": (
            "Let me reconcile the session-scoped number against the event "
            "rollup. The gap is usually gross-vs-net: the dashboard nets out "
            "the consult cost and the session view sometimes shows gross."
        ),
        "commands": [
            _Cmd(
                "uv run python -m app.scripts.seed_demo_metrics_alex",
                "seed_demo_metrics_alex complete: sessions=61 events=214",
            ),
            _Cmd(
                'psql "$DATABASE_URL" -c "select kind, sum(input_tokens) '
                'from metrics_event where is_demo group by 1 order by 2 desc;"',
                "       kind         |   sum\n"
                "--------------------+---------\n"
                " document.consulted | 1410000\n"
                " tokens.saved.summary_only | 468900\n"
                " tokens.saved.cache | 278300",
            ),
        ],
        "edits": [
            _Edit("app/core/metrics/ledger.py", 16, 6),
        ],
        "closing": (
            "Confirmed: the session view was showing avoided-rediscovery gross "
            "while the dashboard subtracts consult cost for net. Both agree "
            "once you compare the same column."
        ),
    },
    "nia": {
        "opening": (
            "Before writing anything I'll check whether an existing document "
            "already covers this — reuse beats a near-duplicate every time the "
            "repo, files, and intent line up."
        ),
        "commands": [
            _Cmd(
                'rg -n "referenced_by" app/core/v2_documents.py',
                "612:    def append_referenced_by(...):\n"
                "640:        # only on material reuse, not preview-only touches",
            ),
            _Cmd(
                "git log --oneline -5 -- docs/",
                "a1c2d3e docs: patch canonical incident doc\n"
                "9f8e7d6 docs: add evidence anchors\n"
                "4b5a6c7 docs: reuse-vs-create criteria",
            ),
        ],
        "edits": [
            _Edit("app/core/v2_documents.py", 22, 4),
            _Edit("docs/planning/referenced-by-update-policy.md", 31, 8),
        ],
        "closing": (
            "Patched the canonical doc rather than forking it, pinned the "
            "evidence anchors to click-target nouns, and added a referenced-by "
            "row only because this was material reuse."
        ),
    },
}

_DEFAULT_CONTENT = _SESSION_CONTENT_BANK["nia"]


def _referenced_slugs_for_spec(spec: dict[str, Any]) -> list[str]:
    """Ordered, de-duplicated doc slugs this session consulted."""

    slugs: list[str] = [str(item["slug"]) for item in (spec.get("consultations") or [])]
    anchor = spec.get("anchor_slug")
    if anchor:
        slugs.append(str(anchor))
    ordered: list[str] = []
    seen: set[str] = set()
    for slug in slugs:
        if slug and slug not in seen:
            ordered.append(slug)
            seen.add(slug)
    return ordered


def _session_title_for_spec(spec: dict[str, Any], ref_slugs: list[str]) -> str:
    """Concise session title derived from the user's ask (the prompt).

    The prompt is always coherent with the session's specialist, whereas the
    consulted documents are distributed across domains by the metrics targets
    and would otherwise title (say) a metrics session with a Stripe doc. Falls
    back to a consulted-doc title only when the prompt is empty.
    """

    prompt = " ".join(str(spec.get("prompt") or "").split()).rstrip(".")
    if prompt:
        return (prompt[:117] + "…") if len(prompt) > 118 else prompt
    for slug in ref_slugs:
        title = DOCUMENT_SLUG_TITLES.get(slug)
        if title:
            return title[:120]
    return "Taskforce session"


def _build_session_transcript(
    spec: dict[str, Any],
    *,
    index: int,
    ref_slugs: list[str],
) -> list[dict[str, Any]]:
    """A full prompt→reply→work→reply transcript for one seeded session."""

    slug = str(spec.get("specialist_slug") or "")
    name = _SPECIALIST_NAMES.get(slug, "Taskforce")
    bank = _SESSION_CONTENT_BANK.get(slug, _DEFAULT_CONTENT)
    commands: list[_Cmd] = bank["commands"]
    edits: list[_Edit] = bank["edits"]

    events: list[dict[str, Any]] = []
    events.append(
        {
            "kind": "prompt",
            "role": "user",
            "who": "Alex Lee",
            "text": str(spec["prompt"]),
        }
    )
    events.append(
        {
            "kind": "reply",
            "role": "assistant",
            "who": name,
            "text": str(bank["opening"]),
        }
    )

    consult_titles = [DOCUMENT_SLUG_TITLES.get(slug, slug) for slug in ref_slugs][:4]
    if consult_titles:
        joined = "; ".join(consult_titles)
        note = (
            f"Taskforce routed to {name} and surfaced "
            f"{len(consult_titles)} prior document(s): {joined}."
        )
    else:
        note = f"Taskforce routed this session to {name}."
    events.append({"kind": "note", "who": "Taskforce", "note": note[:4000]})

    # Two commands + a reply + one or two edits, rotated by index for variety.
    picked_cmds = [
        commands[index % len(commands)],
        commands[(index + 1) % len(commands)],
    ]
    for cmd in picked_cmds:
        events.append(
            {
                "kind": "command",
                "who": name,
                "cmd": cmd.cmd[:2000],
                "output": cmd.output[:4000],
                "exit_code": cmd.exit_code,
            }
        )

    edit_count = 2 if index % 2 == 0 and len(edits) > 1 else 1
    for offset in range(edit_count):
        edit = edits[(index + offset) % len(edits)]
        events.append(
            {
                "kind": "edit",
                "who": name,
                "file": edit.file[:1024],
                "added": edit.added,
                "removed": edit.removed,
            }
        )

    closing = f"{spec.get('summary', '').rstrip('.')}. {bank['closing']}".strip()
    events.append(
        {
            "kind": "reply",
            "role": "assistant",
            "who": name,
            "text": closing[:4000],
        }
    )
    return events


def _seed_session_archive(
    session: Session,
    user: User,
    *,
    session_id: str,
    spec: dict[str, Any],
    base_occurred_at: datetime,
    index: int,
    docs_by_slug: dict[str, V2Document],
) -> None:
    """Write a rich archive + transcript so the Ledger detail view is full."""

    ref_slugs = _referenced_slugs_for_spec(spec)
    ref_ids = [str(docs_by_slug[slug].id) for slug in ref_slugs if slug in docs_by_slug]
    events = _build_session_transcript(spec, index=index, ref_slugs=ref_slugs)

    harness = _HARNESS_ROTATION[index % len(_HARNESS_ROTATION)]
    model_id = _HARNESS_MODELS[harness]
    repo = str(spec.get("repo") or "al-exe/Taskforce")
    cwd = f"/home/alexlee/dev/{repo.split('/')[-1]}"

    message_count = 0
    command_count = 0
    edit_count = 0
    last_occurred = base_occurred_at
    for order, event in enumerate(events):
        occurred = base_occurred_at + timedelta(seconds=45 + order * 95)
        last_occurred = occurred
        kind = event["kind"]
        if kind in ("prompt", "reply"):
            message_count += 1
        elif kind == "command":
            command_count += 1
        elif kind == "edit":
            edit_count += 1
        session.add(
            TaskforceSessionEvent(
                session_id=session_id,
                actor_id=user.id,
                organization_id=user.organization_id,
                is_demo=True,
                source_event_id=f"tf198seed-{session_id}-{order}",
                source_order=order,
                kind=kind,
                role=event.get("role"),
                who=event.get("who"),
                text=event.get("text"),
                cmd=event.get("cmd"),
                exit_code=event.get("exit_code"),
                output=event.get("output"),
                file=event.get("file"),
                added=event.get("added"),
                removed=event.get("removed"),
                note=event.get("note"),
                repo=repo,
                occurred_at=occurred,
                created_at=occurred,
            )
        )

    ended_at = last_occurred + timedelta(seconds=75)
    duration_ms = int((ended_at - base_occurred_at).total_seconds() * 1000)
    base_tokens = int(
        spec.get("cache_tokens", 0)
        + spec.get("summary_only_tokens", 0)
        + spec.get("reuse_tokens", 0)
    )
    if base_tokens <= 0:
        base_tokens = sum(
            int(item.get("avoided_tokens") or 0)
            for item in (spec.get("consultations") or [])
        )
    input_tokens = max(6200, base_tokens)
    output_tokens = int(input_tokens * 0.18)
    cache_read_tokens = int(spec.get("cache_tokens", 0)) or int(input_tokens * 0.42)
    cache_write_tokens = int(input_tokens * 0.09)

    title = _session_title_for_spec(spec, ref_slugs)
    archive = TaskforceSessionArchive(
        session_id=session_id,
        actor_id=user.id,
        organization_id=user.organization_id,
        is_demo=True,
        client=harness,
        specialist_slug=spec.get("specialist_slug"),
        harness_label=harness,
        harness_version=_HARNESS_VERSIONS[harness],
        model_id=model_id,
        repo=repo,
        branch=spec.get("branch"),
        cwd=cwd,
        title=str(spec["prompt"])[:255],
        conversation_summary=str(spec.get("summary") or "")[:255] or None,
        display_name=title,
        started_at=base_occurred_at,
        ended_at=ended_at,
        last_seen_at=ended_at,
        last_turn_ended_at=ended_at,
        duration_ms=duration_ms,
        imported_at=base_occurred_at,
        message_count=message_count,
        command_count=command_count,
        edit_count=edit_count,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        referenced_document_ids=ref_ids,
        source_metadata={
            "seeded": True,
            "source": "tf-198-demo-agent-seed",
            "kind": "final",
            "outcome": "completed",
            "documents_consulted_count": len(ref_ids),
            "summary_points_count": 3,
            "details_sections_count": 2,
            "decisions_count": 1,
            "has_structured_payload": True,
        },
        created_at=base_occurred_at,
        updated_at=ended_at,
    )
    session.add(archive)


def _delete_existing_seeded_archives(session: Session, user: User) -> None:
    """Drop prior seeded archives + transcript events for an idempotent reseed."""

    events = session.exec(
        select(TaskforceSessionEvent)
        .where(TaskforceSessionEvent.actor_id == user.id)
        .where(col(TaskforceSessionEvent.is_demo).is_(True))
        .where(col(TaskforceSessionEvent.source_event_id).like("tf198seed-%"))
    ).all()
    for event in events:
        session.delete(event)
    archives = session.exec(
        select(TaskforceSessionArchive)
        .where(TaskforceSessionArchive.actor_id == user.id)
        .where(col(TaskforceSessionArchive.is_demo).is_(True))
        .where(TaskforceSessionArchive.source_metadata["seeded"].astext == "true")
    ).all()
    for archive in archives:
        session.delete(archive)
    session.flush()


def _usd_for_tokens(
    model_id: str, *, input_tokens: int, output_tokens: int = 0
) -> Decimal:
    input_rate, output_rate = _RATES_BY_MODEL.get(
        model_id, (_OPUS_INPUT_RATE, _OPUS_OUTPUT_RATE)
    )
    return (Decimal(input_tokens) * input_rate) + (Decimal(output_tokens) * output_rate)


def _split_saved_triple(total: int) -> tuple[int, int, int]:
    cache = int(total * _SAVED_CACHE_7D / _TOKENS_SAVED_7D)
    summary = int(total * _SAVED_SUMMARY_7D / _TOKENS_SAVED_7D)
    reuse = total - cache - summary
    return cache, summary, reuse


def _distribute(total: int, weights: list[int]) -> list[int]:
    if not weights:
        return []
    weight_sum = sum(weights)
    if weight_sum <= 0:
        even = total // len(weights)
        return [even] * len(weights)
    parts = [int(total * weight / weight_sum) for weight in weights]
    remainder = total - sum(parts)
    for index in range(remainder):
        parts[index % len(parts)] += 1
    return parts


def _all_demo_document_slugs() -> list[str]:
    return list(DOCUMENT_SLUG_TITLES.keys())


def _build_metrics_session_specs() -> list[dict[str, Any]]:
    """Synthetic sessions that hit the TF-198 demo metrics dashboard targets."""

    specs: list[dict[str, Any]] = []
    slugs = _all_demo_document_slugs()
    consult_7d = slugs[:23]
    consult_prev = slugs[:17]
    avoided_7d = _distribute(_AVOIDED_REDISCOVERY_7D, [1] * len(consult_7d))
    avoided_prev = _distribute(_AVOIDED_REDISCOVERY_PREV_7D, [1] * len(consult_prev))

    consult_index = 0
    for day_index, daily_saved in enumerate(_DAILY_SAVED_7D):
        days_ago = 7 - day_index
        cache, summary, reuse = _split_saved_triple(daily_saved)
        day_count = (
            3
            if consult_index + 3 <= len(consult_7d)
            else len(consult_7d) - consult_index
        )
        day_consults = consult_7d[consult_index : consult_index + day_count]
        day_avoided = avoided_7d[consult_index : consult_index + day_count]
        consult_index += day_count
        specs.append(
            {
                "days_ago": days_ago,
                "hour": 9 + (day_index % 5),
                "specialist_slug": "vega",
                "prompt": _VEGA_DAILY_CONSULT_PROMPTS[
                    day_index % len(_VEGA_DAILY_CONSULT_PROMPTS)
                ],
                "summary": "Surfaced related V2 documents on discover.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/metrics-seed",
                "consultations": [
                    {"slug": slug, "avoided_tokens": avoided}
                    for slug, avoided in zip(day_consults, day_avoided, strict=True)
                ],
                "cache_tokens": cache,
                "summary_only_tokens": summary,
                "reuse_tokens": reuse,
            }
        )

    prev_daily = int(_TOKENS_SAVED_PREV_7D / 7)
    prev_consult_index = 0
    for day_offset in range(7):
        days_ago = 8 + day_offset
        cache, summary, reuse = _split_saved_triple(prev_daily)
        remaining = len(consult_prev) - prev_consult_index
        if remaining <= 0:
            break
        day_count = min(3, remaining)
        day_consults = consult_prev[prev_consult_index : prev_consult_index + day_count]
        day_avoided = avoided_prev[prev_consult_index : prev_consult_index + day_count]
        prev_consult_index += day_count
        specs.append(
            {
                "days_ago": days_ago,
                "hour": 14,
                "specialist_slug": "mira",
                "prompt": _MIRA_PREV_FOLLOWUP_PROMPTS[
                    day_offset % len(_MIRA_PREV_FOLLOWUP_PROMPTS)
                ],
                "summary": "Reused prior consult summaries.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/metrics-seed-prev",
                "consultations": [
                    {"slug": slug, "avoided_tokens": avoided}
                    for slug, avoided in zip(day_consults, day_avoided, strict=True)
                ],
                "cache_tokens": cache,
                "summary_only_tokens": summary,
                "reuse_tokens": reuse,
            }
        )

    anchor_slug = slugs[0]
    for offset in range(_REUSED_BEGIN_7D):
        specs.append(
            {
                "days_ago": offset % 8,
                "hour": 16,
                "specialist_slug": "nia",
                "prompt": _NIA_BEGIN_REUSE_PROMPTS[
                    offset % len(_NIA_BEGIN_REUSE_PROMPTS)
                ],
                "summary": "Congruence engine chose reuse.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/begin-reuse",
                "anchor_slug": anchor_slug,
                "begin_reused": True,
            }
        )
    for offset in range(_CREATED_BEGIN_7D):
        specs.append(
            {
                "days_ago": (offset + 1) % 8,
                "hour": 17,
                "specialist_slug": "nia",
                "prompt": _NIA_BEGIN_CREATE_PROMPTS[
                    offset % len(_NIA_BEGIN_CREATE_PROMPTS)
                ],
                "summary": "Congruence engine declined reuse.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/begin-create",
                "anchor_slug": slugs[offset % len(slugs)],
                "begin_created": True,
            }
        )
    for offset in range(_REUSED_BEGIN_PREV_7D):
        specs.append(
            {
                "days_ago": 8 + (offset % 7),
                "hour": 11,
                "specialist_slug": "orin",
                "prompt": "Reuse on begin (prior week).",
                "summary": "Prior-window reuse decision.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/begin-reuse-prev",
                "anchor_slug": anchor_slug,
                "begin_reused": True,
            }
        )
    for offset in range(_CREATED_BEGIN_PREV_7D):
        specs.append(
            {
                "days_ago": 9 + (offset % 6),
                "hour": 12,
                "specialist_slug": "orin",
                "prompt": "Create on begin (prior week).",
                "summary": "Prior-window create decision.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/begin-create-prev",
                "anchor_slug": slugs[(offset + 3) % len(slugs)],
                "begin_created": True,
            }
        )

    consumed_anchor = slugs[0]
    for index, (model_id, tokens, usd) in enumerate(_CONSUMED_BY_MODEL_7D):
        specs.append(
            {
                "days_ago": 3,
                "hour": 18,
                "specialist_slug": "vega",
                "prompt": _VEGA_CONSUMED_PROMPTS_7D[
                    index % len(_VEGA_CONSUMED_PROMPTS_7D)
                ],
                "summary": "Harness and summarizer usage.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/consumed",
                "anchor_slug": consumed_anchor,
                "consumed": [
                    {"model_id": model_id, "input_tokens": tokens, "usd": usd}
                ],
            }
        )
    for index, (model_id, tokens, usd) in enumerate(_CONSUMED_BY_MODEL_PREV_7D):
        specs.append(
            {
                "days_ago": 10,
                "hour": 18,
                "specialist_slug": "vega",
                "prompt": _VEGA_CONSUMED_PROMPTS_PREV_7D[
                    index % len(_VEGA_CONSUMED_PROMPTS_PREV_7D)
                ],
                "summary": "Prior-window harness usage.",
                "repo": "al-exe/Taskforce",
                "branch": "demo/consumed-prev",
                "anchor_slug": consumed_anchor,
                "consumed": [
                    {"model_id": model_id, "input_tokens": tokens, "usd": usd}
                ],
            }
        )

    for index, invocation in enumerate(ALEX_DEMO_INVOCATIONS):
        if invocation["days_ago"] <= 14:
            continue
        specs.append(
            {
                "days_ago": invocation["days_ago"],
                "hour": 10 + (index % 6),
                "specialist_slug": invocation["specialist_slug"],
                "prompt": invocation["prompt"],
                "summary": invocation["summary"],
                "repo": invocation["repo"],
                "branch": invocation["branch"],
                "consultations": [
                    {
                        "slug": slug,
                        "avoided_tokens": max(
                            4000, invocation["tokens"] // len(invocation["documents"])
                        ),
                    }
                    for slug in invocation["documents"]
                ],
                "cache_tokens": int(invocation["tokens"] * 0.25),
                "summary_only_tokens": int(invocation["tokens"] * 0.45),
                "reuse_tokens": int(invocation["tokens"] * 0.1)
                if index % 2 == 0
                else 0,
                "begin_reused": index % 3 == 0,
                "begin_created": index in {4, 9},
            }
        )
    return specs


def _delete_existing_seeded_metrics(session: Session, user: User) -> None:
    events = session.exec(
        select(MetricsEvent)
        .where(MetricsEvent.user_id == user.id)
        .where(col(MetricsEvent.is_demo).is_(True))
        .where(MetricsEvent.payload["seeded"].astext == "true")
    ).all()
    for event in events:
        session.delete(event)
    session.flush()


def seed_demo_metrics_for_user(session: Session, user: User) -> MetricsSeedResult:
    """Seed demo metrics_event rows tuned for the TF-198 dashboard targets."""

    seed_agents(session, user)
    session.flush()
    _delete_existing_seeded_metrics(session, user)
    _delete_existing_seeded_archives(session, user)

    docs_by_slug = _document_by_slug(session, user)
    session_specs = _build_metrics_session_specs()
    events_created = 0

    def _add(event: MetricsEvent) -> None:
        nonlocal events_created
        session.add(event)
        events_created += 1

    for index, spec in enumerate(session_specs):
        session_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"tf-198-{user.id}-{index}"))
        base_occurred_at = _event_dt(spec["days_ago"], spec.get("hour", 10))
        model_id = MODEL_ID
        consultations: list[dict[str, Any]] = list(spec.get("consultations") or [])
        anchor_slug = spec.get("anchor_slug")
        if not anchor_slug and consultations:
            anchor_slug = consultations[0]["slug"]
        anchor_doc = docs_by_slug.get(anchor_slug) if anchor_slug else None
        if anchor_doc is None and consultations:
            continue
        if anchor_doc is None and not spec.get("consumed"):
            continue

        net_saved_tokens = sum(
            int(item.get("avoided_tokens") or 0) for item in consultations
        )
        base_payload: dict[str, Any] = {
            "seeded": True,
            "source": "tf-198-demo-agent-seed",
            "specialist_slug": spec["specialist_slug"],
            "session_id": session_id,
            "prompt": spec["prompt"],
            "summary": spec["summary"],
            "repo": spec["repo"],
            "branch": spec["branch"],
            "agent_client": "codex",
            "outcome": "completed",
            "documents_consulted_count": len(consultations),
            "net_saved_tokens": net_saved_tokens,
        }

        for doc_idx, consult in enumerate(consultations):
            document = docs_by_slug.get(consult["slug"])
            if document is None:
                continue
            avoided_tokens = int(consult["avoided_tokens"])
            doc_occurred_at = base_occurred_at + timedelta(minutes=5 * doc_idx)
            _add(
                MetricsEvent(
                    occurred_at=doc_occurred_at,
                    user_id=user.id,
                    organization_id=user.organization_id,
                    document_id=document.id,
                    kind=METRICS_EVENT_DOCUMENT_CONSULTED,
                    model_id=model_id,
                    input_tokens=avoided_tokens,
                    output_tokens=0,
                    usd_amount=_usd_for_tokens(model_id, input_tokens=avoided_tokens),
                    is_demo=True,
                    payload={
                        **base_payload,
                        "net_saved_tokens": avoided_tokens,
                    },
                )
            )

        savings_anchor = anchor_doc
        if savings_anchor is not None:
            cache_tokens = int(spec.get("cache_tokens") or 0)
            if cache_tokens > 0:
                _add(
                    MetricsEvent(
                        occurred_at=base_occurred_at + timedelta(minutes=20),
                        user_id=user.id,
                        organization_id=user.organization_id,
                        document_id=savings_anchor.id,
                        kind=METRICS_EVENT_TOKENS_SAVED_CACHE,
                        model_id=model_id,
                        input_tokens=cache_tokens,
                        cache_read_tokens=cache_tokens,
                        output_tokens=0,
                        usd_amount=_usd_for_tokens(model_id, input_tokens=cache_tokens),
                        is_demo=True,
                        payload=base_payload,
                    )
                )
            summary_only_tokens = int(spec.get("summary_only_tokens") or 0)
            if summary_only_tokens > 0:
                _add(
                    MetricsEvent(
                        occurred_at=base_occurred_at + timedelta(minutes=22),
                        user_id=user.id,
                        organization_id=user.organization_id,
                        document_id=savings_anchor.id,
                        kind=METRICS_EVENT_TOKENS_SAVED_SUMMARY_ONLY,
                        model_id=model_id,
                        input_tokens=summary_only_tokens,
                        output_tokens=0,
                        usd_amount=_usd_for_tokens(
                            model_id, input_tokens=summary_only_tokens
                        ),
                        is_demo=True,
                        payload={
                            **base_payload,
                            "details_tokens": summary_only_tokens + 1500,
                        },
                    )
                )
            reuse_tokens = int(spec.get("reuse_tokens") or 0)
            if reuse_tokens > 0:
                _add(
                    MetricsEvent(
                        occurred_at=base_occurred_at + timedelta(minutes=24),
                        user_id=user.id,
                        organization_id=user.organization_id,
                        document_id=savings_anchor.id,
                        kind=METRICS_EVENT_TOKENS_SAVED_REUSE,
                        model_id=model_id,
                        input_tokens=reuse_tokens,
                        output_tokens=0,
                        usd_amount=_usd_for_tokens(model_id, input_tokens=reuse_tokens),
                        is_demo=True,
                        payload=base_payload,
                    )
                )

        if spec.get("begin_reused") and anchor_doc is not None:
            _add(
                MetricsEvent(
                    occurred_at=base_occurred_at + timedelta(minutes=26),
                    user_id=user.id,
                    organization_id=user.organization_id,
                    document_id=anchor_doc.id,
                    kind=METRICS_EVENT_DOCUMENT_REUSED,
                    model_id=model_id,
                    input_tokens=0,
                    output_tokens=0,
                    usd_amount=None,
                    is_demo=True,
                    payload=base_payload,
                )
            )
        if spec.get("begin_created") and anchor_doc is not None:
            _add(
                MetricsEvent(
                    occurred_at=base_occurred_at + timedelta(minutes=28),
                    user_id=user.id,
                    organization_id=user.organization_id,
                    document_id=anchor_doc.id,
                    kind=METRICS_EVENT_DOCUMENT_CREATED,
                    model_id=model_id,
                    input_tokens=0,
                    output_tokens=0,
                    usd_amount=None,
                    is_demo=True,
                    payload=base_payload,
                )
            )

        for consumed_idx, consumed in enumerate(spec.get("consumed") or []):
            consumed_model = consumed["model_id"]
            consumed_tokens = int(consumed["input_tokens"])
            consumed_usd = consumed.get("usd")
            if consumed_usd is None:
                consumed_usd = _usd_for_tokens(
                    consumed_model, input_tokens=consumed_tokens
                )
            doc_id = anchor_doc.id if anchor_doc is not None else None
            _add(
                MetricsEvent(
                    occurred_at=base_occurred_at + timedelta(minutes=30 + consumed_idx),
                    user_id=user.id,
                    organization_id=user.organization_id,
                    document_id=doc_id,
                    kind=METRICS_EVENT_TOKENS_CONSUMED,
                    model_id=consumed_model,
                    input_tokens=consumed_tokens,
                    output_tokens=0,
                    usd_amount=consumed_usd,
                    is_demo=True,
                    payload=base_payload,
                )
            )

        # This session materialized metrics events, so give it a rich archive
        # + transcript for the Ledger detail view (harness, counts, transcript).
        _seed_session_archive(
            session,
            user,
            session_id=session_id,
            spec=spec,
            base_occurred_at=base_occurred_at,
            index=index,
            docs_by_slug=docs_by_slug,
        )

    return MetricsSeedResult(
        sessions_created=len(session_specs),
        events_created=events_created,
    )


def seed_demo_metrics_for_alex(
    session: Session, *, email: str = "20894826+al-exe@users.noreply.github.com"
) -> MetricsSeedResult:
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        raise ValueError(f"User {email} not found")
    return seed_demo_metrics_for_user(session, user)
