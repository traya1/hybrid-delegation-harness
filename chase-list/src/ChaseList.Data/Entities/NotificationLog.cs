namespace ChaseList.Data.Entities;

/// <summary>
/// Log of a notification sent to an attendee about a wishlist item.
/// </summary>
public class NotificationLog
{
    public Guid NotificationId { get; set; }
    public Guid WishlistItemId { get; set; }
    public Channel Channel { get; set; }
    public string TemplateKey { get; set; } = string.Empty;
    public DateTime? SentAt { get; set; }
    public string DeliveryStatus { get; set; } = "queued";
    public string? ProviderMessageId { get; set; }
    public DateTime CreatedAt { get; set; }

    public WishlistItem? WishlistItem { get; set; }
}
