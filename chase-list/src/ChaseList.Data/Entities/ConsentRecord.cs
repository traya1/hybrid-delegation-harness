namespace ChaseList.Data.Entities;

/// <summary>
/// Consent record for an attendee at a specific event.
/// </summary>
public class ConsentRecord
{
    public Guid ConsentId { get; set; }
    public Guid AttendeeId { get; set; }
    public ConsentType ConsentType { get; set; }
    public string ConsentTextSnapshot { get; set; } = string.Empty;
    public DateTime ConsentedAt { get; set; }
    public DateTime? RevokedAt { get; set; }

    public AttendeeEventProfile? Attendee { get; set; }
}
