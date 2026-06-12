# Task 001 — Scaffold Chase List solution and EF Core 10 domain model

## Context

This is the first build task of the Show Chase List MVP (see `../plan.md`, Week 1
D1–2). The product lets trade-show attendees scan a QR code and file "chase"
requests for Pokémon cards; the vendor sees a demand board and notifies attendees
when a card turns up. The stack is Azure Functions on Flex Consumption (.NET 10
isolated worker), EF Core 10 against Azure SQL, and a React SPA (later task).

This task creates the solution skeleton and the complete persistence model so
every later task (catalog sync, public API, vendor API, notification queue) has
a compilable foundation. No Azure resources, no external APIs, no UI — code and
tests only, everything new under `chase-list/`.

## Specification

Create this layout under `chase-list/` (the only directory you may write to):

```
chase-list/
  ChaseList.sln
  src/ChaseList.Data/           # net10.0 class library
  src/ChaseList.Functions/      # .NET 10 isolated Functions host
  tests/ChaseList.Data.Tests/   # xunit test project
```

### 1. ChaseList.Data (class library, net10.0)

Packages: `Microsoft.EntityFrameworkCore.SqlServer` (10.0.x latest),
`Microsoft.EntityFrameworkCore.Design` (10.0.x latest).

Create one entity class per table below, in an `Entities/` folder, with a
`ChaseListDbContext` whose fluent configuration reproduces this DDL exactly —
same column types/lengths, nullability, defaults (`HasDefaultValueSql`),
unique constraints, and indexes (including the filtered index):

```sql
CREATE TABLE Vendor (
    VendorId        UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    LegalName       NVARCHAR(200) NOT NULL,
    DisplayName     NVARCHAR(100) NOT NULL,
    EntraObjectId   NVARCHAR(64)  NOT NULL UNIQUE,
    CreatedAt       DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE Event (
    EventId             UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    VendorId            UNIQUEIDENTIFIER NOT NULL REFERENCES Vendor(VendorId),
    Name                NVARCHAR(200) NOT NULL,
    Location            NVARCHAR(200) NULL,
    BoothLabel          NVARCHAR(50)  NULL,
    StartDate           DATE NOT NULL,
    EndDate             DATE NOT NULL,
    RetentionPolicyDays TINYINT NOT NULL DEFAULT 3,
    QrSlug              NVARCHAR(40) NOT NULL UNIQUE,
    IsActive            BIT NOT NULL DEFAULT 1,
    CreatedAt           DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX IX_Event_Vendor ON Event(VendorId, IsActive);

CREATE TABLE AttendeeEventProfile (
    AttendeeId          UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    EventId             UNIQUEIDENTIFIER NOT NULL REFERENCES Event(EventId),
    FirstName           NVARCHAR(60)  NOT NULL,
    LastInitial         NCHAR(1)      NOT NULL,
    EmailEncrypted      VARBINARY(512) NULL,
    PhoneEncrypted      VARBINARY(256) NULL,
    PreferredChannel    TINYINT NOT NULL,
    AgeConfirmed        BIT NOT NULL,
    SelfServiceToken    UNIQUEIDENTIFIER NOT NULL DEFAULT NEWID(),
    CreatedAt           DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    ExpiresAt           DATETIME2 NOT NULL,
    PurgedAt            DATETIME2 NULL
);
CREATE INDEX IX_Attendee_Event ON AttendeeEventProfile(EventId);
CREATE INDEX IX_Attendee_Expiry ON AttendeeEventProfile(ExpiresAt) WHERE PurgedAt IS NULL;

CREATE TABLE CardCatalog (
    CardId          NVARCHAR(40) NOT NULL PRIMARY KEY,
    Name            NVARCHAR(120) NOT NULL,
    SetName         NVARCHAR(120) NOT NULL,
    CollectorNumber NVARCHAR(20)  NOT NULL,
    Rarity          NVARCHAR(60)  NULL,
    ImageUrlSmall   NVARCHAR(400) NULL,
    SourceUpdatedAt DATETIME2 NOT NULL
);
CREATE INDEX IX_Card_Name ON CardCatalog(Name);

CREATE TABLE WishlistItem (
    WishlistItemId  UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    AttendeeId      UNIQUEIDENTIFIER NOT NULL REFERENCES AttendeeEventProfile(AttendeeId),
    CardId          NVARCHAR(40) NULL REFERENCES CardCatalog(CardId),
    FreeTextCard    NVARCHAR(200) NULL,
    Variant         NVARCHAR(60)  NULL,
    DesiredCondition NVARCHAR(30) NULL,
    GradedPreference TINYINT NOT NULL DEFAULT 0,
    BudgetMin       DECIMAL(10,2) NULL,
    BudgetMax       DECIMAL(10,2) NULL,
    Notes           NVARCHAR(400) NULL,
    Status          TINYINT NOT NULL DEFAULT 1,
    CreatedAt       DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX IX_Wishlist_Attendee ON WishlistItem(AttendeeId);
CREATE INDEX IX_Wishlist_Status   ON WishlistItem(Status) INCLUDE (CardId, AttendeeId);

CREATE TABLE ConsentRecord (
    ConsentId           UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    AttendeeId          UNIQUEIDENTIFIER NOT NULL REFERENCES AttendeeEventProfile(AttendeeId),
    ConsentType         TINYINT NOT NULL,
    ConsentTextSnapshot NVARCHAR(1000) NOT NULL,
    ConsentedAt         DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    RevokedAt           DATETIME2 NULL
);
CREATE INDEX IX_Consent_Attendee ON ConsentRecord(AttendeeId, ConsentType);

CREATE TABLE NotificationLog (
    NotificationId  UNIQUEIDENTIFIER NOT NULL DEFAULT NEWSEQUENTIALID() PRIMARY KEY,
    WishlistItemId  UNIQUEIDENTIFIER NOT NULL REFERENCES WishlistItem(WishlistItemId),
    Channel         TINYINT NOT NULL,
    TemplateKey     NVARCHAR(60) NOT NULL,
    SentAt          DATETIME2 NULL,
    DeliveryStatus  NVARCHAR(30) NOT NULL DEFAULT 'queued',
    ProviderMessageId NVARCHAR(120) NULL,
    CreatedAt       DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE FunnelEvent (
    FunnelEventId   BIGINT IDENTITY PRIMARY KEY,
    EventId         UNIQUEIDENTIFIER NOT NULL REFERENCES Event(EventId),
    Stage           TINYINT NOT NULL,
    SessionId       NVARCHAR(64) NOT NULL,
    OccurredAt      DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX IX_Funnel_Event ON FunnelEvent(EventId, Stage);
```

Additional requirements:

- Model `PreferredChannel`, `GradedPreference`, `Status` (wishlist), `ConsentType`,
  `Channel`, and `Stage` as C# enums backed by `byte` (TINYINT); `FunnelEventId`
  is `long` with identity. `DeliveryStatus` stays a string.
- `ChaseListDbContext` exposes a nullable `Guid? CurrentVendorId` property and
  configures an EF Core 10 **named** query filter on `Event`:
  `HasQueryFilter("TenantFilter", e => CurrentVendorId == null || e.VendorId == CurrentVendorId)`.
  Filters apply only to root entity types, so `Event` is the single filtered
  entity; child rows are reached through it.
- Add an `IDesignTimeDbContextFactory<ChaseListDbContext>` that calls
  `UseAzureSql("Server=(local);Database=ChaseList;Integrated Security=true;TrustServerCertificate=true")`
  so `dotnet ef` works without a running app host.
- Generate the initial migration:
  `dotnet ef migrations add InitialCreate --project src/ChaseList.Data`
  (run from `chase-list/`). The migration must create all 8 tables.

### 2. ChaseList.Functions (.NET 10 isolated worker, net10.0)

Packages: `Microsoft.Azure.Functions.Worker` (>= 2.50.0),
`Microsoft.Azure.Functions.Worker.Sdk` (>= 2.0.5),
`Microsoft.Azure.Functions.Worker.Extensions.Http.AspNetCore` (>= 2.0.0).
Project reference to `ChaseList.Data`.

- `Program.cs`: `var builder = FunctionsApplication.CreateBuilder(args);`
  then `builder.ConfigureFunctionsWebApplication();`, register the DbContext via
  `builder.Services.AddDbContext<ChaseListDbContext>(o => o.UseAzureSql(builder.Configuration.GetConnectionString("ChaseList")));`,
  then `builder.Build().Run();`.
- One HTTP function `HealthFunction`: `[HttpTrigger(AuthorizationLevel.Anonymous, "get", Route = "public/health")]`
  returning `200 OK` with `{ "status": "ok" }` as an `IActionResult`.
- Include `host.json` (`"version": "2.0"`) and `local.settings.json` with
  `FUNCTIONS_WORKER_RUNTIME: dotnet-isolated`, an empty placeholder connection
  string, and **no real secrets**. Add a `chase-list/.gitignore` covering
  `bin/`, `obj/`, and `local.settings.json` is allowed to stay committed only
  because it contains placeholders — keep it secret-free.

### 3. ChaseList.Data.Tests (xunit, net10.0)

Packages: `xunit`, `xunit.runner.visualstudio`, `Microsoft.NET.Test.Sdk`,
project reference to `ChaseList.Data`. Tests must not require a live SQL server —
build the model via `DbContextOptionsBuilder<ChaseListDbContext>` with
`UseAzureSql("Server=unused;Database=unused")` and inspect `context.Model`:

- the model finalizes with exactly the 8 expected entity types;
- `Event` has a query filter (tenant filter) configured;
- `Vendor.EntraObjectId` and `Event.QrSlug` have unique indexes/constraints;
- `AttendeeEventProfile` has the filtered index on `ExpiresAt`
  (`HasFilter("[PurgedAt] IS NULL")`);
- key GUID properties have `NEWSEQUENTIALID()` default SQL.

### Acceptance criteria

1. `dotnet build ChaseList.sln` succeeds from `chase-list/` with zero warnings
   treated as errors disabled (default settings are fine).
2. `dotnet test` passes.
3. `src/ChaseList.Data/Migrations/` contains the `InitialCreate` migration
   creating all 8 tables.
4. No files created or modified outside `chase-list/`.

### Out of scope (later tasks)

Bicep/infrastructure, Scrydex catalog sync, Entra External ID auth, queue +
notification channels, ExpirySweep, the React SPA, and any deployment workflow.
Do not add packages beyond those listed.

## Reference

- `../plan.md` — full MVP build plan; the **Data model (Azure SQL DDL)** and
  **Architecture (MVP)** sections are the source of truth this task implements.
- [[dev-worker-guidelines]] — development methodology (prove → protect →
  stabilize → harden).

---

**Context block 1: [[dev-worker-guidelines]]**

# Development Workflow

**Goal:** move quickly at first, then make the solution safe to keep, easy to understand, and ready to grow in the ways that actually matter.

## Related Notes

* [[vault/README]] explains how reusable guidance fits into the project knowledge base.
* [`orchestration/prompts/dev.md`](../../orchestration/prompts/dev.md) applies this workflow in the developer prompt.

## Phase 1: Prove it

Make the feature work.

This phase is allowed to be rough. The goal is to prove the behavior, validate the approach, and reduce uncertainty. Temporary comments, verbose naming, and imperfect structure are acceptable here.

### Rules for this phase 1

* Prioritize working behavior over elegance.
* Use clear temporary code over clever code.
* Do not confuse “working” with “done.”
* Keep the mess contained; do not let exploratory shortcuts spread across the codebase.

## Phase 2: Protect it

Lock the behavior down with tests.

Once the feature works, protect the intended behavior before making deeper changes. Tests should validate business logic and expected outcomes, not just specific implementation details.

### Rules for this phase 2

* Add or update tests before major cleanup.
* Treat tests as the contract for expected behavior.
* Refactoring is not complete unless behavior remains protected.

## Phase 3: Stabilize it

Refactor for readability and sound design.

Now that behavior is protected, make the code understandable and maintainable. This is where temporary naming, excessive comments, confusing structure, and weak boundaries should be cleaned up.

### Rules for this phase 3

* Rename things so intent is obvious.
* Prefer self-explanatory code over explanatory comments.
* Use comments mainly for why, constraints, or tradeoffs.
* Improve boundaries, reduce coupling, and remove misleading abstractions.
* The code should make sense to another developer without live narration.

## Phase 4: Harden it

Address the risks that actually matter.

Only after the code is understandable and behavior is protected should the team invest in deeper hardening work. “Scale” is too broad to be a useful instruction by itself, so this phase should be driven by the actual risk.

Examples:

* If the risk is maintainability, improve architecture and modularity.
* If the risk is team handoff, improve naming, API clarity, and documentation.
* If the risk is performance, measure first and optimize second.
* If the risk is reliability, improve error handling, observability, and recovery paths.

### Rules for this phase 4

* Do not optimize based on guesswork.
* Do not add complexity for hypothetical future needs.
* Harden the code in response to real usage, real risks, or clear near-term expectations.

---

## Team Standard

Code should not be considered complete at the “ugly but working” stage.

A feature is ready to share, review, merge, or hand off when:

* the behavior works,
* the behavior is protected by tests,
* the code is readable,
* the design is not misleading,
* and any deeper hardening is based on actual risk rather than vague future-proofing.

---

## What this workflow is trying to prevent

This workflow is meant to prevent a few common failures:

* treating prototype code as finished code,
* using tests as an excuse to keep poor structure,
* optimizing before the code is understandable,
* building for every possible future instead of the likely one,
* and handing teammates code that only makes sense with verbal explanation.

---
