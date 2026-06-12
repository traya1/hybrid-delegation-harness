using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Design;

namespace ChaseList.Data;

/// <summary>
/// Design-time DbContext factory for EF Core tooling (dotnet ef migrations).
/// </summary>
public class ChaseListDbContextFactory : IDesignTimeDbContextFactory<ChaseListDbContext>
{
    public ChaseListDbContext CreateDbContext(string[] args)
    {
        var optionsBuilder = new DbContextOptionsBuilder<ChaseListDbContext>();
        optionsBuilder.UseAzureSql(
            "Server=(local);Database=ChaseList;Integrated Security=true;TrustServerCertificate=true");

        return new ChaseListDbContext(optionsBuilder.Options);
    }
}
