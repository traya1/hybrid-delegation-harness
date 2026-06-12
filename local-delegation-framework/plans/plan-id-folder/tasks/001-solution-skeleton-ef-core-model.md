---
agent: dev
depends_on: []
files_touched: []
id: '001'
new_files_allowed:
- chase-list/
status: review
title: Scaffold Chase List solution and EF Core 10 domain model
validated_refs:
- 'learn-mcp: https://learn.microsoft.com/azure/azure-functions/dotnet-isolated-process-guide
  — .NET 10 isolated worker requires Microsoft.Azure.Functions.Worker >= 2.50.0 and
  Worker.Sdk >= 2.0.5; FunctionsApplication.CreateBuilder(args) + ConfigureFunctionsWebApplication()
  with Worker.Extensions.Http.AspNetCore >= 2.0.0; project = console app with Program.cs,
  host.json, local.settings.json (accessed 2026-06-12)'
- 'learn-mcp: https://learn.microsoft.com/ef/core/what-is-new/ef-core-10.0/whatsnew
  — EF Core 10 is LTS (Nov 2025, supported to Nov 2028), requires .NET 10; named query
  filters HasQueryFilter("TenantFilter", ...) supported (accessed 2026-06-12)'
- 'learn-mcp: https://learn.microsoft.com/ef/core/querying/filters — multi-tenancy
  via HasQueryFilter referencing a context-instance tenant id; filters only on root
  entity types (accessed 2026-06-12)'
- 'learn-mcp: https://learn.microsoft.com/ef/core/providers/sql-server/ — Azure SQL
  via Microsoft.EntityFrameworkCore.SqlServer package, UseAzureSql(connectionString)
  (EF 9+); Design package needed for migrations (accessed 2026-06-12)'
---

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