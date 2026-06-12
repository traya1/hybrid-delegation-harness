using Microsoft.Azure.Functions.Worker;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using ChaseList.Data;

var builder = FunctionsApplication.CreateBuilder(args);

builder.ConfigureFunctionsWebApplication();

// Register DbContext with Azure SQL connection string from configuration
builder.Services.AddDbContext<ChaseListDbContext>(options =>
    options.UseAzureSql(
        builder.Configuration.GetConnectionString("ChaseList")
        ?? "Server=(local);Database=ChaseList;Integrated Security=true;TrustServerCertificate=true"));

var host = builder.Build();
host.Run();
