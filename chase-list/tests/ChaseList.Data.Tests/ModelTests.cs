using ChaseList.Data;
using Microsoft.EntityFrameworkCore;
using Xunit;

namespace ChaseList.Data.Tests;

/// <summary>
/// Verifies the EF Core model is correctly configured without requiring a live SQL server.
/// </summary>
public class ModelTests
{
    private readonly ChaseListDbContext _context;
    private readonly IModel _model;

    public ModelTests()
    {
        var options = new DbContextOptionsBuilder<ChaseListDbContext>()
            .UseAzureSql("Server=unused;Database=unused")
            .Options;

        _context = new ChaseListDbContext(options);
        _model = _context.Model;
    }

    #region Entity count and types

    [Fact]
    public void Model_contains_exactly_8_entity_types()
    {
        var entityNames = _model.GetEntityTypes()
            .Select(t => t.Name)
            .OrderBy(n => n)
            .ToList();

        Assert.Equal(8, entityNames.Count);

        var expected = new[]
        {
            "ChaseList.Data.Entities.AttendeeEventProfile",
            "ChaseList.Data.Entities.CardCatalog",
            "ChaseList.Data.Entities.ConsentRecord",
            "ChaseList.Data.Entities.Event",
            "ChaseList.Data.Entities.FunnelEvent",
            "ChaseList.Data.Entities.NotificationLog",
            "ChaseList.Data.Entities.Vendor",
            "ChaseList.Data.Entities.WishlistItem",
        };

        Assert.Equal(expected, entityNames);
    }

    #endregion

    #region Event tenant query filter

    [Fact]
    public void Event_has_tenant_query_filter_configured()
    {
        var entityType = _model.GetEntityTypes().Single(t => t.Name == "ChaseList.Data.Entities.Event");
        var filters = entityType.GetQueryFilters();

        Assert.NotEmpty(filters);

        var tenantFilter = filters.FirstOrDefault(f => f.Name == "TenantFilter");
        Assert.NotNull(tenantFilter);
    }

    #endregion

    #region Unique indexes on Vendor.EntraObjectId and Event.QrSlug

    [Fact]
    public void Vendor_EntraObjectId_has_unique_index()
    {
        var vendorType = _model.GetEntityTypes().Single(t => t.Name == "ChaseList.Data.Entities.Vendor");
        var uniqueIndexes = vendorType.GetIndexes()
            .Where(i => i.IsUnique)
            .ToList();

        Assert.NotEmpty(uniqueIndexes);

        var entraIndex = uniqueIndexes.FirstOrDefault(i =>
            i.Properties.Any(p => p.Name == "EntraObjectId"));
        Assert.NotNull(entraIndex);
    }

    [Fact]
    public void Event_QrSlug_has_unique_index()
    {
        var eventType = _model.GetEntityTypes().Single(t => t.Name == "ChaseList.Data.Entities.Event");
        var uniqueIndexes = eventType.GetIndexes()
            .Where(i => i.IsUnique)
            .ToList();

        Assert.NotEmpty(uniqueIndexes);

        var qrIndex = uniqueIndexes.FirstOrDefault(i =>
            i.Properties.Any(p => p.Name == "QrSlug"));
        Assert.NotNull(qrIndex);
    }

    #endregion

    #region Filtered index on AttendeeEventProfile.ExpiresAt

    [Fact]
    public void AttendeeEventProfile_ExpiresAt_has_filtered_index()
    {
        var attendeeType = _model.GetEntityTypes().Single(t => t.Name == "ChaseList.Data.Entities.AttendeeEventProfile");
        var filteredIndexes = attendeeType.GetIndexes()
            .Where(i => !string.IsNullOrEmpty(i.GetFilter()))
            .ToList();

        Assert.NotEmpty(filteredIndexes);

        var expiryIndex = filteredIndexes.FirstOrDefault(i =>
            i.Properties.Any(p => p.Name == "ExpiresAt")
            && i.GetFilter()?.Contains("[PurgedAt] IS NULL") == true);
        Assert.NotNull(expiryIndex);
    }

    #endregion

    #region GUID properties with NEWSEQUENTIALID() default SQL

    [Theory]
    [InlineData("ChaseList.Data.Entities.Vendor", "VendorId")]
    [InlineData("ChaseList.Data.Entities.Event", "EventId")]
    [InlineData("ChaseList.Data.Entities.AttendeeEventProfile", "AttendeeId")]
    [InlineData("ChaseList.Data.Entities.WishlistItem", "WishlistItemId")]
    [InlineData("ChaseList.Data.Entities.ConsentRecord", "ConsentId")]
    [InlineData("ChaseList.Data.Entities.NotificationLog", "NotificationId")]
    public void Guid_properties_have_NEWSEQUENTIALID_default_sql(string entityName, string propertyName)
    {
        var entityType = _model.GetEntityTypes().Single(t => t.Name == entityName);
        var property = entityType.FindProperty(propertyName)!;

        Assert.Equal("NEWSEQUENTIALID()", property.GetDefaultValueSql());
    }

    #endregion

    #region Enum types backed by byte (TINYINT)

    [Theory]
    [InlineData("ChaseList.Data.Entities.AttendeeEventProfile", "PreferredChannel")]
    [InlineData("ChaseList.Data.Entities.WishlistItem", "GradedPreference")]
    [InlineData("ChaseList.Data.Entities.WishlistItem", "Status")]
    [InlineData("ChaseList.Data.Entities.ConsentRecord", "ConsentType")]
    [InlineData("ChaseList.Data.Entities.NotificationLog", "Channel")]
    [InlineData("ChaseList.Data.Entities.FunnelEvent", "Stage")]
    public void Enum_properties_are_backed_by_byte(string entityName, string propertyName)
    {
        var entityType = _model.GetEntityTypes().Single(t => t.Name == entityName);
        var property = entityType.FindProperty(propertyName)!;

        Assert.Equal("System.Byte", property.ClrType.FullName);
    }

    #endregion

    #region FunnelEventId is long with identity

    [Fact]
    public void FunnelEventId_is_long_with_identity()
    {
        var funnelType = _model.GetEntityTypes().Single(t => t.Name == "ChaseList.Data.Entities.FunnelEvent");
        var property = funnelType.FindProperty("FunnelEventId")!;

        Assert.Equal(typeof(long), property.ClrType);
        Assert.True(property.ValueGenerated == ValueGenerated.OnAdd);
    }

    #endregion

    #region NotificationLog.DeliveryStatus is string with default

    [Fact]
    public void DeliveryStatus_is_string_with_queued_default()
    {
        var notifType = _model.GetEntityTypes().Single(t => t.Name == "ChaseList.Data.Entities.NotificationLog");
        var property = notifType.FindProperty("DeliveryStatus")!;

        Assert.Equal(typeof(string), property.ClrType);
        Assert.Equal("queued", property.GetDefaultValue());
    }

    #endregion
}
