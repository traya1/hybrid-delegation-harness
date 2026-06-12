namespace ChaseList.Data.Entities;

/// <summary>
/// Funnel tracking stage for attendee journey analytics.
/// </summary>
public enum Stage : byte
{
    /// <summary>
    /// Attendee landed on the QR landing page.
    /// </summary>
    QrLanding = 1,

    /// <summary>
    /// Attendee started filling out the chase form.
    /// </summary>
    FormStart = 2,

    /// <summary>
    /// Attendee submitted the chase form.
    /// </summary>
    FormSubmit = 3,

    /// <summary>
    /// Attendee was notified about a match.
    /// </summary>
    Notified = 4,

    /// <summary>
    /// Vendor manually marked as converted (sold).
    /// </summary>
    Converted = 5,
}
