# Support Ticket Triage Agent

![Eval report: 97.5% category accuracy, 100% escalation recall on 40 tickets](assets/cover.png)

An LLM agent that reads each incoming support ticket and returns, in one structured result: category, priority (P1-P4), sentiment, a customer-effort score with a one-line justification, churn and legal risk flags, a **draft** reply in the customer's language grounded in your knowledge base, and a routing decision (auto-reply draft, team queue, human review, or Slack escalation).

It never sends anything to a customer. Every reply is a draft for a human to approve.

## The problem

Support leads spend the first minutes of every ticket doing the same things: working out what it is, how urgent it is, whether it is an outage or a legal threat hiding in a polite message, who should own it, and what the answer is. That work is repetitive, easy to get wrong when the queue is long, and the cost of a missed P1 is high.

## The solution

For each ticket the agent:

1. **Redacts PII** (emails, phone numbers, card-like numbers) before any text goes to the LLM or to a log.
2. **Retrieves** the most relevant knowledge-base chunks (BM25, no vector database needed) and cites their ids.
3. **Asks the LLM** for a strictly typed result (pydantic v2 schema, validated, one automatic retry on invalid output).
4. **Routes with plain code**, not with the LLM: P1, outage, legal risk, or churn risk on a paying plan go to Slack; low confidence goes to human review; fully KB-answerable low-risk questions become "auto-reply draft"; everything else goes to the right team queue. The rules are in [`src/triage/routing.py`](src/triage/routing.py) and are unit-tested.
5. **Writes an audit log** (JSONL, redacted) of every decision.

## Architecture

```mermaid
flowchart LR
    A[Zendesk / Freshdesk / HelpScout webhook] -->|POST /triage| API[FastAPI]
    B[CSV / JSONL file] --> CLI[triage run]
    API --> P
    CLI --> P
    subgraph P[Triage pipeline]
      direction TB
      R[PII redaction] --> K[BM25 retrieval over KB markdown]
      K --> L[LLM backend<br/>strict JSON schema<br/>validate, retry once]
      L --> D[Deterministic routing rules<br/>+ confidence threshold]
    end
    L -.-> L1[anthropic SDK<br/>your API key]
    L -.-> L2[Claude Code CLI<br/>headless, no API key]
    D --> S[Slack webhook<br/>dry-run by default]
    D --> Q[Team queue / auto-reply DRAFT / human review]
    D --> AU[(Audit log JSONL<br/>redacted)]
```

## Example: real input and output

Request sent to `POST /triage` of a running instance (backend `claude_code`, Business-tier fictional customer):

```json
{
  "ticket_id": 9001,
  "title": "Boards wont load",
  "description": "Hi, nobody on our team (30 users) can open boards since 10:05, we only see a 502. Contact: ops@acme.example, +1 212 555 0100",
  "plan": "Business",
  "channel": "email"
}
```

Response (trimmed to the main fields; `reply_draft` is verbatim):

```json
{
  "ticket_id": "9001",
  "language": "en",
  "category": "outage",
  "priority": "P1",
  "action": "escalate_slack",
  "queue": "incident-response",
  "routing_reasons": ["priority P1", "category outage"],
  "confidence": 0.95,
  "redactions": {"EMAIL": 1, "PHONE": 1},
  "latency_ms": 5420,
  "draft_only": true,
  "reply_draft": "Hello,\n\nThank you for reporting this, and I'm sorry that your team can't open its boards. A 502 error affecting all 30 of your users since 10:05 is something we're treating seriously. Engineering has been alerted and will investigate.\n\nYou can follow the current service status at status.brightboard.example. If you can, please reply with your workspace URL and a screenshot of the error. That will help us investigate faster.\n\nBrightboard Support"
}
```

The email and phone number were replaced with `[EMAIL_1]` / `[PHONE_1]` before the model saw the ticket, and the audit log contains only the redacted form. Because the action was `escalate_slack`, a Slack message was built; with no `SLACK_WEBHOOK_URL` set it was printed as a dry run instead of being sent.

A Portuguese ticket gets a Portuguese draft: see `eval/results.jsonl` (ticket T033/T034) for real examples in Portuguese and Spanish.

## Evaluation results

`python -m triage.eval` runs the agent over a labeled set of 40 fictional tickets (34 English, 3 Portuguese, 3 Spanish) including angry-but-simple, polite-but-outage, sarcasm, multi-issue, a prompt-injection attempt and a deliberately vague ticket. Results of the committed run (`eval/report.md`, `eval/report.html`):

| Metric | Result (40 tickets) |
|---|---|
| Category accuracy | 97.5% (39/40) |
| Priority accuracy (exact) | 92.5% (37/40); 100% within one level |
| Escalation precision / recall | 100% / 100% (11 of 11 tickets that should escalate did, none extra) |
| Failed runs / invalid outputs needing retry | 0 / 0 |
| Latency per ticket | avg 6.2s, p95 9.1s (through the local Claude Code CLI) |
| LLM calls | 40 (one per ticket) |

Read these numbers with the caveats in the Status section: an earlier run of the same set scored priority 95.0% and escalation precision 91.7%, so differences of one ticket are noise. The report lists every miss with the model's own rationale and an analysis. Open `eval/report.html` in a browser for the one-page view.

## Guardrails

- **Draft only.** The result always carries `draft_only: true`; there is no code path that sends mail to a customer.
- **PII redaction** of emails, phone numbers and card-like numbers (13-19 digits) before the LLM call and in every log line. The human agent sees the draft with original values restored. Names are not redacted (needed for the greeting) and the redactor is regex-based: it will miss unusual formats, so review it against your own data.
- **Strict schema.** Pydantic v2 with `extra="forbid"` and enums; one retry that feeds the validation error back to the model; if it still fails the API returns HTTP 502 with `action: human_review` and the audit log records the failure.
- **Confidence threshold.** Below `TRIAGE_CONFIDENCE_THRESHOLD` (default 0.6) a ticket goes to human review. Escalations still escalate, flagged for review. Auto-reply drafts additionally need confidence of at least 0.8.
- **Grounding.** Cited chunk ids are checked against what was actually retrieved; unknown ids are dropped and flagged. A draft without a valid citation is never labelled auto-reply.
- **Prompt-injection posture.** Ticket text is passed as untrusted data and the routing decision is made by code, so text in a ticket cannot directly choose the action (the eval set includes an injection ticket).
- **Audit log** of every decision to `logs/audit.jsonl` (redacted subject/body, labels, action, reasons, cited chunks, latency, backend).
- **Slack is dry-run by default**: the exact payload is printed; it is sent only if `SLACK_WEBHOOK_URL` is set. The payload uses the redacted subject and never includes the customer's message body.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest                                      # 68 tests, no LLM or network needed
```

### With your Anthropic API key

```bash
export LLM_BACKEND=anthropic
export ANTHROPIC_API_KEY=sk-ant-...        # your own key
export ANTHROPIC_MODEL=claude-sonnet-5-5   # any tool-use capable model
triage one --subject "Export board" --body "How do I export my board to CSV?" --tier pro
triage run tickets.csv --out results.jsonl   # CSV or JSONL input
triage serve --port 8000                     # webhook API
```

The anthropic backend uses the official SDK with forced tool use so the output is structured. It is covered by unit tests with a fake client; it has not been run against the live API in this repository because no API key was available (see Status).

### With Claude Code (no API key)

If the Claude Code CLI is installed and logged in, it can be the backend:

```bash
export LLM_BACKEND=claude_code             # optional: CLAUDE_CODE_MODEL=sonnet
triage serve --port 8000
python -m triage.eval --backend claude_code
```

It runs `claude -p --output-format json --json-schema ... --tools "" --system-prompt ...` in a scratch directory with tools, MCP servers, slash commands, session persistence and project settings disabled, so the model sees only the prompt. This is what produced the demo and eval outputs in this repo. It is a convenience for demos and offline evaluation; for production traffic use the API-key backend.

### Webhook API

```bash
curl -X POST localhost:8000/triage -H "Content-Type: application/json" \
  -d '{"id":"1001","subject":"Duplicate charge","body":"We were charged twice for March.","customer_tier":"enterprise"}'
```

`GET /health` for a liveness check. Set `WEBHOOK_SECRET` to require an `X-Webhook-Secret` header. The ticket model also accepts common helpdesk field names (`ticket_id`, `title`, `description`, `plan`, `requester_email`) so a helpdesk webhook body maps onto it without a translation layer.

### Plugging into Zendesk, Freshdesk or HelpScout

All three can call an HTTP endpoint when a ticket is created:

- **Zendesk:** create a webhook (Admin Center > Apps and integrations > Webhooks) pointing at `https://your-host/triage` with method POST and format JSON, then a trigger "Ticket is created" > "Notify webhook" with a JSON body such as `{"ticket_id": "{{ticket.id}}", "title": "{{ticket.title}}", "description": "{{ticket.description}}", "plan": "<your plan custom field placeholder>"}`.
- **Freshdesk:** Admin > Workflows > Automations > Ticket Creation > "Trigger Webhook" (POST, JSON) with `{{ticket.id}}`, `{{ticket.subject}}`, `{{ticket.description_text}}`.
- **HelpScout:** a webhook for the conversation-created event pointing at the same endpoint (field mapping needed, since its payload is a fixed shape rather than a template).

Two practical notes. First, placeholders that contain quotes or line breaks must be JSON-escaped according to each helpdesk's own documentation. Second, this repository returns the triage result in the HTTP response and the audit log; **writing it back into the helpdesk (tags, priority, an internal note with the draft) is not implemented** and is the natural next step for a client project. None of these three integrations has been tested against a live helpdesk here.

## Knowledge base

`kb/core/` holds the triage policy and reply style guide that are always in the prompt. `kb/articles/` holds the retrievable FAQ/policy chunks (split on `##` headings; ids look like `billing-and-refunds#refund-policy`). The knowledge base describes a fictional SaaS called Brightboard. To use your own, replace the markdown files or set `KB_DIR`. Each chunk may end with a `Keywords (pt/es): ...` line; this is how Portuguese and Spanish tickets match English articles with plain BM25 (a vector search would not need it).

## Project layout

```
src/triage/        models, pii, kb (BM25), prompts, agent, routing, slack, audit, api, cli
src/triage/backends/   anthropic_backend.py, claude_code.py
src/triage/eval/       runner, metrics, report (md + html), python -m triage.eval
kb/core, kb/articles   policy + FAQ markdown
eval/                  dataset.jsonl, results.jsonl, report.md, report.html, analysis.md
tests/                 68 pytest tests (no LLM)
```

## Status and honesty notes

- **The dataset is fictional.** 40 tickets and the Brightboard knowledge base were written for this project. Gold labels were assigned by the author before the run; priority and some category boundaries are judgement calls. There are no real customers, no client results and no production traffic behind any number here.
- **The model outputs are real.** Everything in `eval/results.jsonl` and the example above was produced by actually running the pipeline through the Claude Code CLI (model alias `sonnet`). Nothing is mocked in the eval. Two full runs were made: an earlier run (kept in `eval/previous_run/`) and the committed one made after fixing a PII placeholder-label bug; no prompt templates or gold labels were changed between them. The model is not deterministic, so expect small differences between runs.
- **Small sample.** 40 tickets: one ticket is 2.5 percentage points. Measure on your own historical tickets before trusting any accuracy figure.
- **Not verified:** the `anthropic` backend against the live API (unit-tested with a fake client only); Slack delivery to a real webhook (payload formatting and the HTTP call are tested against a mock transport); live Zendesk/Freshdesk/HelpScout webhooks.
- **Not implemented:** writing results back to the helpdesk, authentication beyond a shared secret, rate limiting, a persistent queue, and a review UI.
- Latency numbers are for the local CLI path (process start-up included), not an API deployment.


---

**Want this on your helpdesk** (Zendesk, Freshdesk, HelpScout, Intercom) with your own policies and an eval set built from your real tickets? Reach me on [Upwork](https://www.upwork.com/freelancers/~01975cca92b38f6d58).
