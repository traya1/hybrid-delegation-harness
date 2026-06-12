namespace ChaseList.Data.Entities;

/// <summary>
/// Trade-show vendor / exhibitor tenant.
/// </summary>
public class Vendor
{
    public Guid VendorId { get; set; }
    public string LegalName { get; set; } = string.Empty;
    public string DisplayName { get; set; } = string.Empty;
    public string EntraObjectId { get; set; } = string.Empty;
    public DateTime CreatedAt { get; set; }

    public ICollection<Event> Events { get; set; } = new List<Event>();
}
