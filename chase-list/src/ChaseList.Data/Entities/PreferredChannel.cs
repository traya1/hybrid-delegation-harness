namespace ChaseList.Data.Entities;

/// <summary>
/// Preferred notification channel for an attendee.
/// </summary>
public enum PreferredChannel : byte
{
    /// <summary>
    /// Email notification.
    /// </summary>
    Email = 1,

    /// <summary>
    /// SMS notification.
    /// </summary>
    Sms = 2,
}
