namespace ChaseList.Data.Entities;

/// <summary>
/// Attendee profile scoped to a specific event.
/// </summary>
public class AttendeeEventProfile
{
    public Guid AttendeeId { get; set; }
    public Guid EventId { get; set; }
    public string FirstName { get; set; } = string.Empty;
    public char LastInitial { get; set; }
    public byte[]? EmailEncrypted { get; set; }
    public byte[]? PhoneEncrypted { get; set; }
    public PreferredChannel PreferredChannel { get; set; }
    public bool AgeConfirmed { get; set; }
    public Guid SelfServiceToken { get; set; } = Guid.NewGuid();
    public DateTime CreatedAt { get; set; }
    public DateTime ExpiresAt { get; set; }
    public DateTime? PurgedAt { get; set; }

    public Event? Event { get; set; }
    public ICollection<WishlistItem> WishlistItems { get; set; } = new List<WishlistItem>();
    public ICollection<ConsentRecord> Consents { get; set; } = new List<ConsentRecord>();
}
