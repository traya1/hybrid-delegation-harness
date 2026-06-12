# Validation Evidence — 001: Scaffold Chase List solution and EF Core 10 domain model

**Validated:** 2026-06-12
**Validated by:** claude (chat agent, task-authoring tier)

## Sources

### learn-mcp: https://learn.microsoft.com/azure/azure-functions/dotnet-isolated-process-guide — .NET 10 isolated worker package minimums and project shape (accessed 2026-06-12)

Checked the supported-versions and package-references sections of the isolated
worker guide. Confirmed:

- .NET 10 requires `Microsoft.Azure.Functions.Worker` **2.50.0 or later** and
  `Microsoft.Azure.Functions.Worker.Sdk` **2.0.5 or later** (the 1.x line is not
  sufficient for net10.0).
- The 2.x core packages add `IHostApplicationBuilder` support; the documented
  startup is `var builder = FunctionsApplication.CreateBuilder(args);` followed by
  `builder.ConfigureFunctionsWebApplication();` and `builder.Build().Run();`.
- ASP.NET Core integration (HttpRequest/IActionResult triggers) requires
  `Microsoft.Azure.Functions.Worker.Extensions.Http.AspNetCore` **>= 2.0.0** when
  used with `IHostApplicationBuilder`.
- An isolated-worker project is a console app consisting of the `.csproj`,
  `Program.cs`, function code files, `host.json`, and `local.settings.json`.
- .NET 10 apps cannot run on the legacy Linux Consumption plan — Flex Consumption
  is required, which matches the hosting decision already made in `../plan.md`
  (Rev 2).

This fixes the exact packages, versions, and `Program.cs` shape specified for
`ChaseList.Functions`.

### learn-mcp: https://learn.microsoft.com/ef/core/what-is-new/ef-core-10.0/whatsnew — EF Core 10 release status and named query filters (accessed 2026-06-12)

Confirmed EF Core 10.0 was released November 2025, is an LTS release supported
until November 10, 2028, and requires the .NET 10 SDK/runtime (it will not run on
earlier .NET). Confirmed the new **named query filters** feature:
`modelBuilder.Entity<T>().HasQueryFilter("FilterName", expr)` with selective
disabling via `IgnoreQueryFilters(["FilterName"])`. This validates the
`"TenantFilter"` named filter the task specifies on `Event`.

### learn-mcp: https://learn.microsoft.com/ef/core/querying/filters — multi-tenancy filter pattern and limitations (accessed 2026-06-12)

Confirmed the documented multi-tenancy pattern references a tenant id held on the
context instance from inside the filter expression (the filter re-evaluates per
context instance). Confirmed the limitation that filters can only be defined on
the **root entity type** of a hierarchy — which is why the task filters `Event`
(the tenant boundary) rather than attempting filters on child tables reached
through it. Also noted plain `HasQueryFilter(expr)` calls overwrite each other,
reinforcing the named-filter choice for future composability (e.g. adding a
purge/soft-delete filter later without clobbering the tenant filter).

### learn-mcp: https://learn.microsoft.com/ef/core/providers/sql-server/ — Azure SQL provider configuration (accessed 2026-06-12)

Confirmed Azure SQL uses the `Microsoft.EntityFrameworkCore.SqlServer` package
with `UseAzureSql(connectionString)` (introduced EF Core 9, present in the
EF Core 10 API surface as `SqlServerDbContextOptionsExtensions.UseAzureSql` and
the `AddAzureSql<TContext>` DI shortcut in v10.0.0). Confirmed via the companion
Azure SQL + EF Core quickstart that `Microsoft.EntityFrameworkCore.Design` is the
package required for `dotnet ef migrations` support. This validates the provider
call in the design-time factory, the Functions DI registration, and the
migrations step.

## Conclusions

- The planned approach is valid: a net10.0 three-project solution
  (Data / Functions / Tests) with EF Core 10 named query filters and an
  `InitialCreate` migration generated through a design-time factory against the
  `UseAzureSql` provider is fully supported by current, first-party
  documentation, and the package floor versions named in the task are the
  documented minimums for .NET 10.
- Open risks the sources could not confirm:
  - Exact patch versions (`Microsoft.EntityFrameworkCore.*` 10.0.x,
    `Microsoft.Azure.Functions.Worker` 2.5x.x) are to be resolved by the dev
    agent at execution time via `dotnet add package` (latest stable); the task
    pins floors, not patches.
  - Migration SQL fidelity to the hand-written DDL in `../plan.md` (e.g. the
    `INCLUDE` columns on `IX_Wishlist_Status`, filtered index syntax) must be
    verified in review by inspecting the generated migration, since the docs
    describe the APIs (`HasFilter`, `IncludeProperties`) but the exact emitted
    SQL was not validated here.
