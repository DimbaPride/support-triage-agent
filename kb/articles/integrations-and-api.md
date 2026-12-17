# Integrations and API

## API rate limits
Requests per minute per workspace: Pro 100, Business 300, Enterprise 1,000 (short bursts allowed). Free has no API access. Over the limit the API returns HTTP 429 with a Retry-After header; clients should back off and retry. Enterprise can request a higher limit through their account manager.
Keywords (pt/es): limite de requisições rate limit 429 límite de solicitudes api

## API tokens
Create tokens at Settings > API > Tokens. Tokens inherit the creator's permissions. Revoke a token immediately if it may be exposed.
Keywords (pt/es): token api chave de api clave api

## Webhooks
Webhook events: task.created, task.updated, task.deleted, comment.created. Deliveries are retried 5 times over one hour. Each request carries an X-Brightboard-Signature header (HMAC-SHA256 of the body). If a webhook endpoint returns non-2xx for 24 hours it is disabled and the owner is emailed. If events stop arriving for a working endpoint, collect the webhook ID and timestamps of missed events for engineering.
Keywords (pt/es): webhook eventos não chegam eventos no llegan

## Slack integration
Settings > Integrations > Slack. If notifications stop, reconnect: Settings > Integrations > Slack > Reconnect (tokens are revoked when a Slack admin changes app permissions). The Brightboard app must be invited to the target channel with /invite @Brightboard.
Keywords (pt/es): slack notificações notificaciones integração

## Google Calendar sync
Settings > Integrations > Google Calendar. Sync is two-way for due dates. If events appear duplicated, disconnect and reconnect the integration and make sure only one Brightboard workspace is linked to the same Google calendar.
Keywords (pt/es): google calendar agenda calendário eventos duplicados duplica eventos sincronização sincronización

## Known issues
- Calendar view can show tasks one day off for workspaces set to a UTC+10 or greater timezone while the workspace timezone is "auto". Workaround: set the workspace timezone explicitly at Settings > Workspace > Timezone. A fix is in progress; no date is committed.
- Gantt drag can fail to save on very large boards (more than 2,000 tasks); reload and retry.
Keywords (pt/es): problema conhecido fuso horário zona horaria calendar day off
