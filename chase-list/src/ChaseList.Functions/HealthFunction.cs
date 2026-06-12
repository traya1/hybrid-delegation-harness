using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Azure.Functions.Worker;
using Microsoft.Extensions.Logging;

namespace ChaseList.Functions;

/// <summary>
/// Public health-check endpoint for the Functions app.
/// </summary>
public class HealthFunction
{
    private readonly ILogger<HealthFunction> _logger;

    public HealthFunction(ILogger<HealthFunction> logger)
    {
        _logger = logger;
    }

    [Function("health")]
    [HttpTrigger(AuthorizationLevel.Anonymous, "get", Route = "public/health")]
    public IActionResult Run([HttpTrigger] HttpRequest req)
    {
        _logger.LogInformation("Health check requested");
        return new OkObjectResult(new { status = "ok" });
    }
}
