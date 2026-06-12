# Show Chase List — MVP Build Plan

**Target:** Single-vendor (you), multi-tenant-ready, email-first MVP deployable at your first show in ~4 weeks.
**Stack:** Azure Static Web Apps Free (React + Vite, static hosting only) · Azure Functions on **Flex Consumption** (.NET 10 isolated worker, **EF Core 10**) · Azure SQL Database **free offer** (serverless GP) · Entra External ID (vendor auth only) · **ACS Email** · **Twilio SMS (toll-free)** behind channel abstraction · **Scrydex** card data · **GitHub + GitHub Actions** · **GoDaddy** domain.

> **Rev 3 (2026-06-12) — provider decisions cemented (all pricing re-verified this revision):**
> - **SMS: Twilio, toll-free number.** Toll-free lease $2.15/mo; SMS $0.0083/segment list + carrier pass-through surcharges (~$0.003–0.0065/segment) ≈ $0.011–0.015 all-in per segment. Toll-free requires verification (1–3 wk) but no 10DLC campaign registration. Note: Twilio **trial accounts cannot use toll-free numbers** — fund the account before number purchase.
> - **Email: ACS Email** ($0.00025/email + $0.00012/MB — hundreds of emails/mo rounds to pennies). Twilio's email product is SendGrid, a separate account whose free tier has been discontinued; ACS wins on cost and keeps email in the Azure plane.
> - **Card data: Scrydex** (pokemontcg.io has been folded into Scrydex). Credit-based: most requests = 1 credit; **no free tier** — Starter is **$29/mo for 5,000 credits** (+$0.006/overage). With the local-cache architecture (bulk seed once, daily delta sync), expected burn is well under 1,000 credits/mo. Scrydex's own docs recommend caching — our architecture is aligned. *Note: this is now the single largest line item in the budget, bigger than all Azure costs combined; it's the price of first-party Pokémon data with active maintenance.*
> - **Repo/CI-CD: GitHub + GitHub Actions** (free for public repos; 2,000 min/mo free for private). SWA and Functions both have first-class deploy actions.
> - **Frontend: React + Vite** (confirmed). **Data access: EF Core 10** (pairs with .NET 10; migrations-as-code replaces the dbup script).
> - **Domain: GoDaddy** (existing account). Eyes-open trade-off: .com renewal runs ~$19.99–21.99/yr vs ~$10/yr at at-cost registrars (Cloudflare/Porkbun) — a ~$1/mo convenience tax, and reports conflict on whether WHOIS privacy is included (check your account). Acceptable for MVP; domains transfer between registrars with zero downtime if you ever care.

> **Rev 2 (2026-06-11) — validated against learn.microsoft.com:**
> - **.NET 8 → .NET 10.** Functions isolated worker GA support is .NET 8 / 9 / 10; .NET 10 is LTS (EOS Nov 14, 2028) while .NET 8 support ends Nov 10, 2026. .NET 11 is preview-only (GA ~Nov 2026) and not in the Functions GA support matrix.
> - **Hosting plan: Flex Consumption**, Microsoft's recommended serverless plan. Legacy Linux Consumption is frozen (no new language versions; .NET 9 is its last) and retires Sept 30, 2028.
> - **No SWA↔Functions linking.** "Bring your own functions" requires SWA Standard ($9/mo) and its supported-plan list (Consumption/Premium/Dedicated) does not include Flex. SWA Free managed functions are HTTP-only (no queue/timer triggers) and cap at .NET 9. Architecture: SWA Free hosts the SPA; the Flex Function App serves the API on its own hostname with CORS; Entra External ID JWTs validated in the API (we never depended on SWA built-in auth).
> - **Azure SQL: use the free offer** — 100,000 vCore-seconds + 32 GB data + 32 GB backup free per month, per database (up to 10 per subscription), any subscription type, no time limit. Configure "auto-pause until next month" so overage can never bill. DB line item: $0.
> - Confirmed: Entra External ID core is free for first 50,000 MAU; Azure AD B2C is end-of-sale for new customers (since May 1, 2025), so External ID is the correct (and only) choice.
> - Confirmed: in-process .NET model retires Nov 10, 2026 — isolated worker was already the right call.

---

## Phase 0 — Prerequisites (start today, all parallel)

| # | Item | Owner action | Lead time |
| --- | ------ | -------------- | ----------- |
| 0.1 | Texas LLC via SOSDirect | File today ($300 + card fee) | ~2–5 business days |
| 0.2 | EIN | IRS online, same day after LLC approval | Same day |
| 0.3 | Domain + landing page | Buy domain; 1-page site with product description, privacy policy, SMS opt-in/opt-out language | 1 day |
| 0.4 | Privacy policy + Terms | Must explicitly cover: data collected, event-scoped retention, deletion rights, SMS consent language ("Msg & data rates may apply. Reply STOP to opt out.") | 1 day |
| 0.5 | Azure subscription + resource group | `rg-chaselist-prod`, budget alert at $50/mo | 1 hour |
| 0.6 | Toll-free verification submission | Submit the day EIN lands (via chosen SMS provider). Requires items 0.2–0.4 | 1–3 weeks after submission |

> **Critical-path note:** Nothing in Weeks 1–3 blocks on 0.6. SMS is a Week 4+ feature flag flip.

---

## Architecture (MVP)

```text
Attendee phone ──QR──> SWA Free (React SPA, static hosting only)
                         │  fetch via CORS to api.<domain>
                         ├── /api/public/*  (anonymous, rate-limited)
                         └── /api/vendor/*  (Entra External ID JWT, validated in API)
                                  │
                 Azure Functions — Flex Consumption (.NET 10 isolated)
                                  │
              ┌───────────────────┼──────────────────────┐
        Azure SQL serverless   Queue (Storage Queue)   ACS Email
        (free offer, auto-     notification-requests    │
         pause until next         │                 [SMS channel: stub
         month)              Timer triggers:         until toll-free
                             - expiry sweep (hourly) verified]
                             - card catalog sync (daily)
```

Single Function App (Flex Consumption supports all triggers — HTTP, queue, timer — in one app). Single database. No microservices. No SWA↔Functions linking: the SPA calls the Function App's hostname directly (or `api.<domain>` custom domain) with CORS configured on the Function App. The queue exists only so a vendor's "Notify" click returns instantly and sends are retryable.

---

## Data model (Azure SQL DDL)

Tenant-scoped from day one: everything reaches `Vendor` through `Event`. App-level encryption (AES-GCM via .NET `IDataProtector` or Always Encrypted) on PII columns.

```sql
CREATE TABLE Vendor (
    VendorId        UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    LegalName       NVARCHAR(200) NOT NULL,
    DisplayName     NVARCHAR(100) NOT NULL,
    EntraObjectId   NVARCHAR(64)  NOT NULL UNIQUE,  -- maps the authed principal to the tenant
    CreatedAt       DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE Event (
    EventId             UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    VendorId            UNIQUEIDENTIFIER NOT NULL REFERENCES Vendor(VendorId),
    Name                NVARCHAR(200) NOT NULL,
    Location            NVARCHAR(200) NULL,
    BoothLabel          NVARCHAR(50)  NULL,           -- "Booth 12"
    StartDate           DATE NOT NULL,
    EndDate             DATE NOT NULL,
    RetentionPolicyDays TINYINT NOT NULL DEFAULT 3,   -- PII purge: EndDate + N days
    QrSlug              NVARCHAR(40) NOT NULL UNIQUE, -- /e/{QrSlug} on the SWA
    IsActive            BIT NOT NULL DEFAULT 1,
    CreatedAt           DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX IX_Event_Vendor ON Event(VendorId, IsActive);

CREATE TABLE AttendeeEventProfile (
    AttendeeId          UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    EventId             UNIQUEIDENTIFIER NOT NULL REFERENCES Event(EventId),
    FirstName           NVARCHAR(60)  NOT NULL,
    LastInitial         NCHAR(1)      NOT NULL,        -- only this is ever shown to vendor UI
    EmailEncrypted      VARBINARY(512) NULL,
    PhoneEncrypted      VARBINARY(256) NULL,
    PreferredChannel    TINYINT NOT NULL,              -- 1=email, 2=sms
    AgeConfirmed        BIT NOT NULL,                  -- 18+ checkbox; reject submission if false
    SelfServiceToken    UNIQUEIDENTIFIER NOT NULL DEFAULT NEWID(), -- magic-link delete/manage
    CreatedAt           DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    ExpiresAt           DATETIME2 NOT NULL,            -- Event.EndDate + RetentionPolicyDays
    PurgedAt            DATETIME2 NULL                 -- set by expiry sweep; PII columns nulled
);
CREATE INDEX IX_Attendee_Event ON AttendeeEventProfile(EventId);
CREATE INDEX IX_Attendee_Expiry ON AttendeeEventProfile(ExpiresAt) WHERE PurgedAt IS NULL;

CREATE TABLE CardCatalog (                              -- local cache; autocomplete hits this, never the API
    CardId          NVARCHAR(40) NOT NULL PRIMARY KEY,  -- upstream API id, e.g. "swsh7-215"
    Name            NVARCHAR(120) NOT NULL,
    SetName         NVARCHAR(120) NOT NULL,
    CollectorNumber NVARCHAR(20)  NOT NULL,
    Rarity          NVARCHAR(60)  NULL,
    ImageUrlSmall   NVARCHAR(400) NULL,
    SourceUpdatedAt DATETIME2 NOT NULL
);
CREATE INDEX IX_Card_Name ON CardCatalog(Name);         -- add FTS or LIKE-prefix search; FTS later if needed

CREATE TABLE WishlistItem (
    WishlistItemId  UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    AttendeeId      UNIQUEIDENTIFIER NOT NULL REFERENCES AttendeeEventProfile(AttendeeId),
    CardId          NVARCHAR(40) NULL REFERENCES CardCatalog(CardId), -- null = free-text fallback
    FreeTextCard    NVARCHAR(200) NULL,                 -- "Moonbreon" when catalog match skipped
    Variant         NVARCHAR(60)  NULL,
    DesiredCondition NVARCHAR(30) NULL,                 -- NM / LP / any
    GradedPreference TINYINT NOT NULL DEFAULT 0,        -- 0=any, 1=raw, 2=graded
    BudgetMin       DECIMAL(10,2) NULL,
    BudgetMax       DECIMAL(10,2) NULL,
    Notes           NVARCHAR(400) NULL,
    Status          TINYINT NOT NULL DEFAULT 1,         -- 1=active 2=matched 3=notified 4=closed 5=expired
    CreatedAt       DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX IX_Wishlist_Attendee ON WishlistItem(AttendeeId);
CREATE INDEX IX_Wishlist_Status   ON WishlistItem(Status) INCLUDE (CardId, AttendeeId);

CREATE TABLE ConsentRecord (
    ConsentId           UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    AttendeeId          UNIQUEIDENTIFIER NOT NULL REFERENCES AttendeeEventProfile(AttendeeId),
    ConsentType         TINYINT NOT NULL,               -- 1=event_notification, 2=future_marketing
    ConsentTextSnapshot NVARCHAR(1000) NOT NULL,        -- exact wording shown, verbatim
    ConsentedAt         DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    RevokedAt           DATETIME2 NULL
);
CREATE INDEX IX_Consent_Attendee ON ConsentRecord(AttendeeId, ConsentType);

CREATE TABLE NotificationLog (
    NotificationId  UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    WishlistItemId  UNIQUEIDENTIFIER NOT NULL REFERENCES WishlistItem(WishlistItemId),
    Channel         TINYINT NOT NULL,                   -- 1=email 2=sms
    TemplateKey     NVARCHAR(60) NOT NULL,
    SentAt          DATETIME2 NULL,
    DeliveryStatus  NVARCHAR(30) NOT NULL DEFAULT 'queued', -- queued|sent|delivered|failed|suppressed
    ProviderMessageId NVARCHAR(120) NULL,
    CreatedAt       DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE FunnelEvent (                              -- the instrumentation that sells the product later
    FunnelEventId   BIGINT IDENTITY PRIMARY KEY,
    EventId         UNIQUEIDENTIFIER NOT NULL REFERENCES Event(EventId),
    Stage           TINYINT NOT NULL,                   -- 1=qr_landing 2=form_start 3=form_submit 4=notified 5=converted(manual)
    SessionId       NVARCHAR(64) NOT NULL,              -- anonymous client GUID, not PII
    OccurredAt      DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX IX_Funnel_Event ON FunnelEvent(EventId, Stage);
```

**Expiry sweep semantics:** `UPDATE AttendeeEventProfile SET EmailEncrypted=NULL, PhoneEncrypted=NULL, FirstName='[purged]', PurgedAt=SYSUTCDATETIME() WHERE ExpiresAt < SYSUTCDATETIME() AND PurgedAt IS NULL` — *unless* an unrevoked `ConsentType=2` (future marketing) record exists. WishlistItem rows survive purge as anonymous demand data ("Top 20 chased cards").

---

## API surface (Azure Functions, .NET 10 isolated worker, Flex Consumption)

### Public (anonymous, per-IP rate limit, EventId resolved from QrSlug)

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/public/events/{qrSlug}` | Event banner info for the landing page (name, vendor display name, booth) |
| GET | `/api/public/cards/search?q=&top=10` | Autocomplete against `CardCatalog` (never the upstream API) |
| POST | `/api/public/events/{qrSlug}/chase` | Submit attendee + wishlist items + consents in one transaction. Rejects `AgeConfirmed=false`. Returns nothing sensitive; sends confirmation email containing the magic link |
| GET | `/api/public/manage/{selfServiceToken}` | Attendee self-service view (their items, consent status) |
| DELETE | `/api/public/manage/{selfServiceToken}` | Immediate self-delete (purge PII now, log revocations) |
| POST | `/api/public/funnel` | `{qrSlug, stage, sessionId}` — fire-and-forget instrumentation |

### Vendor (Entra External ID JWT; `VendorId` resolved from token `oid`, never from request body)

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/vendor/events` | List my events |
| POST | `/api/vendor/events` | Create event (generates QrSlug; UI renders QR client-side) |
| PATCH | `/api/vendor/events/{id}` | Edit / deactivate |
| GET | `/api/vendor/events/{id}/board` | The demand board: cards grouped with interest count, notes, statuses |
| GET | `/api/vendor/events/{id}/board/{cardId}` | Drill-in: "Thomas R. — raw NM — $850–$950" rows |
| POST | `/api/vendor/wishlist-items/{id}/notify` | Marks `matched→notified`, enqueues notification message |
| POST | `/api/vendor/wishlist-items/{id}/close` | Manual close (sold / withdrawn) |
| GET | `/api/vendor/events/{id}/funnel` | Scans → starts → submits → notified counts |

### Background (non-HTTP)

| Trigger | Function | Behavior |
| --- | --- | --- |
| Queue `notification-requests` | `SendNotification` | Resolves channel via consent + preference, renders template, calls `INotificationChannel`, writes `NotificationLog`. Poison queue after 3 retries |
| Timer hourly | `ExpirySweep` | PII purge per semantics above; flips stale WishlistItems to `expired` |
| Timer daily 04:00 CT | `CardCatalogSync` | Upserts from **Scrydex** (delta by newest expansions); logs credit consumption; alerts (email to you) on failure — catalog staleness is tolerable, silent failure is not |

---

## Notification channel abstraction

```csharp
public interface INotificationChannel
{
    NotificationChannelType Type { get; }            // Email, Sms
    Task<SendResult> SendAsync(NotificationRequest req, CancellationToken ct);
}

// Week 1: AcsEmailChannel (live)
// Week 1: TwilioSmsChannel registered but feature-flagged off, returning Suppressed
//         until toll-free verification clears
//         + require email always, SMS as optional *additional* channel (decided:
//         simplifies MVP and guarantees the magic-link delete path works)
```

**Email is mandatory, phone optional.** The magic link (confirmation + self-delete) needs a deliverable email anyway, and it makes the SMS-pending state invisible to attendees.

**Twilio implementation (decided):**

- Fund the account day one — **trial accounts can't purchase toll-free numbers**.
- Buy toll-free number ($2.15/mo lease); submit toll-free verification immediately (needs EIN, live site, privacy policy, opt-in language, sample messages — keep notification copy consistent with the samples you submit).
- `TwilioSmsChannel` via the Twilio .NET SDK; send through a Messaging Service (not raw number) so sender identity is swappable at multi-vendor stage.
- Inbound STOP webhook → set `ConsentRecord.RevokedAt`, suppress in `SendNotification`. Twilio also suppresses STOP at the provider level — belt and suspenders.
- Cost basis: $0.0083/segment list + carrier surcharges (~$0.003–0.0065) ≈ **$0.011–0.015 all-in per segment**; keep templates under 160 GSM-7 chars (no emojis — Unicode drops segments to 70 chars) so one notification = one segment.

---

## Week-by-week sequence

### Week 1 — Foundation + attendee flow (the demo exists by Friday)

- D1: File LLC. Register domain on GoDaddy. Create GitHub repo + Actions workflows (SWA deploy action, `Azure/functions-action` for the Flex app, Bicep what-if on PR). Fund Twilio account (trial can't buy toll-free). Provision Azure: SWA (Free, static hosting only), Function App on **Flex Consumption** (.NET 10 isolated, 2048 MB instance, CORS configured for the SWA hostname), **Azure SQL free offer** database (serverless GP, "auto-pause until next month" behavior), Storage account, ACS + Email domain (use Azure-managed domain initially; custom domain after yours has DNS), App Insights. Bicep from the start — reuse your MCSB-baseline patterns, scoped down. Note: Flex Consumption is region-limited; confirm your target region supports it before locking the resource group region.
- D1–2: Solution skeleton: Functions project, **EF Core 10** with migrations-as-code (`dotnet ef migrations` applied via Actions step or startup migration in dev), DbContext with tenant-scoped query filters (`HasQueryFilter` on VendorId where applicable).
- D2–3: `CardCatalogSync` first — you need data before UI. Subscribe to **Scrydex Starter ($29/mo, 5,000 credits)**, store the secret key in Function App settings (Key Vault reference later). Bulk-seed the full Pokémon catalog once (paginated pulls; at ~1 credit/request this is a few hundred credits), then daily delta sync by newest expansions. Verify counts. Budget guard: log credits-consumed per sync run; alert if a run exceeds ~200 credits.
- D3–5: Attendee flow end-to-end: QR landing page (mobile-first, this page *is* the product), autocomplete, chase form, submit transaction, ACS confirmation email with magic link. Funnel POSTs on landing/start/submit.
- **Exit criteria:** you can scan a QR on your phone and file a chase in under 60 seconds (PRD acceptance criterion #1).

### Week 2 — Vendor side

- Entra External ID tenant + app registration; SWA auth integration; provision yourself as Vendor row manually.
- Event CRUD + QR generation (client-side `qrcode` lib, print-ready PNG export).
- Demand board + drill-in views.
- Notify action → queue → `SendNotification` → email template ("Hey {first} — this is {vendor} at {event}. The {card} you were chasing just came in. Booth {booth} until {time}.").
- **Exit criteria:** full loop — attendee files chase, you mark found, attendee receives email — on real devices.

### Week 3 — Trust features + hardening

- Self-service manage/delete page (magic link).
- `ExpirySweep` + verify purge semantics with seeded data, including the future-marketing exemption.
- Rate limiting on public endpoints, input validation, profanity/abuse guard on Notes (it's a public form at a Pokémon show — assume children of all ages type things).
- App Insights dashboards: funnel, queue depth, send failures. Budget alert verification.
- Privacy policy linked from the form; consent checkboxes wired to verbatim `ConsentTextSnapshot`.
- **Exit criteria:** all PRD acceptance criteria pass except SMS.

### Week 4 — Dress rehearsal + show

- Dry run with 5–10 friends/family as attendees on the actual QR placard.
- Print materials: booth placard with QR + one-line value prop ("Tell me what you're chasing — I'll text you if I find it today").
- If toll-free verification has cleared: wire `TwilioSmsChannel`, send test, flip the flag. If not: ship email-only, no attendee-visible difference.
- Work the show. Capture funnel numbers. Talk to every attendee who scans.

---

## Azure resource costs (monthly, MVP scale)

| Resource | SKU / basis (verified 2026-06-12) | Est. $/mo |
| --- | --- | --- |
| Static Web Apps | Free (static hosting; no API linking needed) | $0 |
| Azure Functions | Flex Consumption, on-demand (monthly free grants apply; verify current grant amounts on the Functions pricing page) | $0–3 |
| Azure SQL | **Free offer**: 100K vCore-s + 32 GB data + 32 GB backup/mo, auto-pause-until-next-month = hard $0 ceiling | $0 |
| Storage (queue + blobs) | Standard LRS | ~$1 |
| ACS Email | $0.00025/email + $0.00012/MB (~hundreds of emails/mo) | <$1 |
| Entra External ID | Core free for first 50K MAU | $0 |
| App Insights | PAYG, sampled | $0–3 |
| **Scrydex** | Starter: 5,000 credits (+$0.006/overage); expected burn <1K credits/mo with local cache | **$29** |
| Domain (GoDaddy) | .com renewal ~$19.99–21.99/yr ÷ 12 | ~$2 |
| **Subtotal (pre-SMS)** | | **~$32–39/mo** |
| Twilio toll-free number | lease | $2.15 |
| Twilio SMS sends | $0.0083/segment + carrier surcharges ≈ $0.011–0.015 all-in × low volume | ~$2–10 |
| **Total with SMS** | | **~$36–51/mo** |

One-time: LLC $300 (+ ~$8 SOSDirect card fee). Scrydex is the dominant recurring cost — more than all Azure lines combined. If you ever want to cut it, the source-agnostic sync job can re-seed from a free source (e.g., TCGdex) at the cost of data freshness/fidelity; the schema doesn't change.

---

## PRD acceptance criteria → plan mapping

| Criterion | Where |
| --- | --- |
| Add chase in <60s | Wk1 attendee flow, funnel-instrumented |
| Vendor sees all requested cards per event | Wk2 demand board |
| Manually mark card found | Wk2 notify action (`matched`) |
| One-click notification | Wk2 queue + channel |
| Attendee opt-out | Wk3 magic link + STOP webhook (Wk4+) |
| Event data auto-expires | Wk3 ExpirySweep |
| Limited attendee identity to vendor | `LastInitial` only in board UI; full contact never rendered |
| Future marketing opt-in only | Separate consent checkbox, unchecked by default, separate `ConsentType` |

---

## Deferred (explicitly out of MVP)

Vendor self-signup/billing/Stripe · staff RBAC · pricing data enrichment (PokeTrace et al.) · multi-game support · attendee accounts · push notifications · COPPA parent-consent flow (mitigated by 18+ gate) · white-labeling · 10DLC local numbers (toll-free first).

## Revisit when second vendor signs

Tenant onboarding flow · per-tenant SMS sender identity (their brand vs. platform brand — this is a real 10DLC architecture decision: ISV campaign models) · row-level security in SQL as defense-in-depth · moving Functions → Container Apps if background workload grows.
