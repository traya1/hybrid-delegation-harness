namespace ChaseList.Data.Entities;

/// <summary>
/// Lifecycle status of a wishlist / chase item.
/// </summary>
public enum Status : byte
{
    /// <summary>
    /// Actively being chased.
    /// </summary>
    Active = 1,

    /// <summary>
    /// Card has been found / matched.
    /// </summary>
    Matched = 2,

    /// <summary>
    /// Attendee has been notified about a match.
    /// </summary>
    Notified = 3,

    /// <summary>
    /// Manually closed by the vendor.
    /// </summary>
    Closed = 4,

    /// <summary>
    /// Expired due to event end date + retention policy.
    /// </summary>
    Expired = 5,
}
