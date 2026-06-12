namespace ChaseList.Data.Entities;

/// <summary>
/// Whether the attendee wants a graded card.
/// </summary>
public enum GradedPreference : byte
{
    /// <summary>
    /// No preference — raw or graded is fine.
    /// </summary>
    Any = 0,

    /// <summary>
    /// Raw (ungraded) card only.
    /// </summary>
    Raw = 1,

    /// <summary>
    /// Professionally graded card only.
    /// </summary>
    Graded = 2,
}
