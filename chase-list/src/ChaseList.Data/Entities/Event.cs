namespace ChaseList.Data.Entities;

/// <summary>
/// A trade show event hosted by a vendor.
/// </summary>
public class Event
{
    public Guid EventId { get; set; }
    public Guid VendorId { get; set; }
    public string Name { get; set; } = string.Empty;
    public string? Location { get; set; }
    public string? BoothLabel { get; set; }
    public DateOnly StartDate { get; set; }
    public DateOnly EndDate { get; set; }
    public byte RetentionPolicyDays { get; set; } = 3;
    public string QrSlug { get; set; } = string.Empty;
    public bool IsActive { get; set; } = true;
    public DateTime CreatedAt { get; set; }

    public Vendor? Vendor { get; set; }
    public ICollection<AttendeeEventProfile> Attendees { get; set; } = new List<AttendeeEventProfile>();
    public ICollection<FunnelEvent> FunnelEvents { get; set; } = new List<FunnelEvent>();
}
