namespace ChaseList.Data.Entities;

/// <summary>
/// A wishlist / chase request filed by an attendee.
/// </summary>
public class WishlistItem
{
    public Guid WishlistItemId { get; set; }
    public Guid AttendeeId { get; set; }
    public string? CardId { get; set; }
    public string? FreeTextCard { get; set; }
    public string? Variant { get; set; }
    public string? DesiredCondition { get; set; }
    public GradedPreference GradedPreference { get; set; } = GradedPreference.Any;
    public decimal? BudgetMin { get; set; }
    public decimal? BudgetMax { get; set; }
    public string? Notes { get; set; }
    public Status Status { get; set; } = Status.Active;
    public DateTime CreatedAt { get; set; }

    public AttendeeEventProfile? Attendee { get; set; }
    public CardCatalog? Card { get; set; }
    public ICollection<NotificationLog> Notifications { get; set; } = new List<NotificationLog>();
}
