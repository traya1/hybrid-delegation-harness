namespace ChaseList.Data.Entities;

/// <summary>
/// Notification delivery channel.
/// </summary>
public enum Channel : byte
{
    /// <summary>
    /// Email notification via ACS or similar provider.
    /// </summary>
    Email = 1,

    /// <summary>
    /// SMS notification via Twilio or similar provider.
    /// </summary>
    Sms = 2,
}
