namespace ChaseList.Data.Entities;

/// <summary>
/// A card from the Pokémon TCG catalog.
/// </summary>
public class CardCatalog
{
    public string CardId { get; set; } = string.Empty;
    public string Name { get; set; } = string.Empty;
    public string SetName { get; set; } = string.Empty;
    public string CollectorNumber { get; set; } = string.Empty;
    public string? Rarity { get; set; }
    public string? ImageUrlSmall { get; set; }
    public DateTime SourceUpdatedAt { get; set; }

    public ICollection<WishlistItem> WishlistItems { get; set; } = new List<WishlistItem>();
}
