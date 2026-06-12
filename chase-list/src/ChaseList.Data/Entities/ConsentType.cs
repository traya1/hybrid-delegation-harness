namespace ChaseList.Data.Entities;

/// <summary>
/// Type of consent recorded for an attendee.
/// </summary>
public enum ConsentType : byte
{
    /// <summary>
    /// Consent to receive event-specific chase notifications.
    /// </summary>
    EventNotification = 1,

    /// <summary>
    /// Consent to receive future marketing communications.
    /// </summary>
    FutureMarketing = 2,
}
