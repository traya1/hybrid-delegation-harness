using YamlDotNet.RepresentationModel;

var builder = DistributedApplication.CreateBuilder(args);

// Ollama runtime selection.
// A containerized Ollama needs an NVIDIA GPU to be usable: the CommunityToolkit
// `WithGPUSupport()` wires NVIDIA-only passthrough (nvidia-container-cli), and
// Docker/WSL2 can't accelerate a consumer AMD GPU. Until an NVIDIA card is
// installed, reference the native (AMD-accelerated) Ollama already serving
// http://localhost:11434. Flip `Ollama:UseContainer` to true (appsettings /
// user secrets / Ollama__UseContainer env) to restore the fully Aspire-managed
// container path below once an NVIDIA GPU + Docker GPU passthrough is available.
var useContainer = string.Equals(
    builder.Configuration["Ollama:UseContainer"], "true",
    StringComparison.OrdinalIgnoreCase);
var nativeOllamaEndpoint = builder.Configuration["Ollama:NativeEndpoint"]
    ?? "http://localhost:11434";

// config.yaml is the single source of truth for agent models (WS7 defect 1).
var configYamlPath = Path.GetFullPath(
    Path.Combine(builder.AppHostDirectory, "..", "config.yaml"));

// Plan id is configurable: Orchestrator:PlanId in appsettings / user secrets,
// or the ORCHESTRATOR__PLANID environment variable.
var planId = builder.Configuration["Orchestrator:PlanId"] ?? "harness-improvements";

// Python orchestrator — runs as a managed Aspire resource from the repo root
// (the orchestrator resolves config.yaml against its working directory).
var orchestrator = builder.AddPythonModule("orchestrator", "..", "orchestration")
    .WithArgs("--plan-id", planId)
    .WithEnvironment("ENABLE_INSTRUMENTATION", "true")
    .WithEnvironment("OTEL_SERVICE_NAME", "orchestrator")
    .WithOtlpExporter();

if (useContainer)
{
    // Ollama with GPU support and persistent model storage. Pin the host port
    // to the well-known 11434 so every consumer reaches this single
    // Aspire-managed Ollama at http://localhost:11434 — the judge endpoint
    // (config.yaml) and the manually-launched DevUI both assume that address.
    // Without the pin, AddOllama maps the container's 11434 to a random port.
    var ollama = builder.AddOllama("ollama")
        .WithImageTag("0.30.2")
        .WithDataVolume()
        .WithGPUSupport()
        .WithOpenWebUI()
        .WithEndpoint("http", endpoint => endpoint.Port = 11434);

    // Pull every distinct model declared under agents.<role>.model so no manual
    // `ollama pull` is needed and the AppHost can never drift from the config.
    var modelResources = ReadAgentModels(configYamlPath)
        .Select(model => ollama.AddModel(ToResourceName(model), model))
        .ToList();

    orchestrator.WithEnvironment("OLLAMA_HOST", ollama.GetEndpoint("http"));

    foreach (var model in modelResources)
    {
        orchestrator.WaitFor(model);
    }
}
else
{
    // Native (host) Ollama — AMD-accelerated and already holding the configured
    // models. Still parse config.yaml so a malformed agents/model section is
    // caught at startup even though the AppHost isn't pulling the models here.
    _ = ReadAgentModels(configYamlPath);
    orchestrator.WithEnvironment("OLLAMA_HOST", nativeOllamaEndpoint);
}

builder.Build().Run();

// Reads agents.<role>.model values from config.yaml, de-duplicated, order-preserving.
static IReadOnlyList<string> ReadAgentModels(string configYamlPath)
{
    if (!File.Exists(configYamlPath))
    {
        throw new FileNotFoundException(
            $"config.yaml not found at '{configYamlPath}'; the AppHost reads agent models from it.",
            configYamlPath);
    }

    using var reader = new StreamReader(configYamlPath);
    var yaml = new YamlStream();
    yaml.Load(reader);

    if (yaml.Documents.Count == 0 ||
        yaml.Documents[0].RootNode is not YamlMappingNode root ||
        !root.Children.TryGetValue(new YamlScalarNode("agents"), out var agentsNode) ||
        agentsNode is not YamlMappingNode agents)
    {
        throw new InvalidOperationException(
            $"No 'agents' mapping found in '{configYamlPath}'.");
    }

    var models = new List<string>();
    foreach (var (roleKey, roleValue) in agents.Children)
    {
        if (roleValue is YamlMappingNode role &&
            role.Children.TryGetValue(new YamlScalarNode("model"), out var modelNode) &&
            modelNode is YamlScalarNode { Value.Length: > 0 } scalar)
        {
            if (!models.Contains(scalar.Value!))
            {
                models.Add(scalar.Value!);
            }
        }
        else
        {
            throw new InvalidOperationException(
                $"Agent '{roleKey}' in '{configYamlPath}' has no non-empty 'model' value.");
        }
    }

    if (models.Count == 0)
    {
        throw new InvalidOperationException(
            $"No agent models declared in '{configYamlPath}'.");
    }

    return models;
}

// Sanitizes an Ollama model tag (e.g. "qwen3.6:latest") into a valid Aspire
// resource name (lowercase alphanumerics and dashes).
static string ToResourceName(string model)
{
    var sanitized = new string(
        model.Select(ch => char.IsLetterOrDigit(ch) ? char.ToLowerInvariant(ch) : '-')
             .ToArray())
        .Trim('-');
    return $"model-{sanitized}";
}
