namespace ChaseList.Data.Entities;

/// <summary>
/// Funnel tracking event for analytics.
/// </summary>
public class FunnelEvent
{
    public long FunnelEventId { get; set; }
    public Guid EventId { get; set; }
    public Stage Stage { get; set; }
    public string SessionId { get; set; } = string.Empty;
    public DateTime OccurredAt { get; set; }

    public Event? Event { get; set; }
}
