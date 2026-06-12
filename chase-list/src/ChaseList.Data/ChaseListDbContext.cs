using Microsoft.EntityFrameworkCore;
using ChaseList.Data.Entities;

namespace ChaseList.Data;

/// <summary>
/// EF Core DbContext for the Show Chase List domain model.
/// </summary>
public class ChaseListDbContext : DbContext
{
    /// <summary>
    /// Optional vendor (tenant) ID used by the tenant-scoped query filter on Event.
    /// When null, no filtering is applied; when set, only events owned by this vendor are visible.
    /// </summary>
    public Guid? CurrentVendorId { get; set; }

    public ChaseListDbContext(DbContextOptions<ChaseListDbContext> options)
        : base(options)
    {
    }

    #region DbSets

    public DbSet<Vendor> Vendors => Set<Vendor>();
    public DbSet<Event> Events => Set<Event>();
    public DbSet<AttendeeEventProfile> AttendeeEventProfiles => Set<AttendeeEventProfile>();
    public DbSet<CardCatalog> CardCatalogs => Set<CardCatalog>();
    public DbSet<WishlistItem> WishlistItems => Set<WishlistItem>();
    public DbSet<ConsentRecord> ConsentRecords => Set<ConsentRecord>();
    public DbSet<NotificationLog> NotificationLogs => Set<NotificationLog>();
    public DbSet<FunnelEvent> FunnelEvents => Set<FunnelEvent>();

    #endregion

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        base.OnModelCreating(modelBuilder);

        // ── Vendor ────────────────────────────────────────────────────────
        modelBuilder.Entity<Vendor>(entity =>
        {
            entity.HasKey(e => e.VendorId);

            entity.Property(e => e.VendorId)
                .HasDefaultValueSql("NEWSEQUENTIALID()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.LegalName).IsRequired().HasMaxLength(200);
            entity.Property(e => e.DisplayName).IsRequired().HasMaxLength(100);
            entity.Property(e => e.EntraObjectId).IsRequired().HasMaxLength(64);
            entity.HasIndex(e => e.EntraObjectId).IsUnique();

            entity.Property(e => e.CreatedAt)
                .HasDefaultValueSql("SYSUTCDATETIME()")
                .ValueGeneratedOnAdd();
        });

        // ── Event ─────────────────────────────────────────────────────────
        modelBuilder.Entity<Event>(entity =>
        {
            entity.HasKey(e => e.EventId);

            entity.Property(e => e.EventId)
                .HasDefaultValueSql("NEWSEQUENTIALID()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.Name).IsRequired().HasMaxLength(200);
            entity.Property(e => e.Location).HasMaxLength(200);
            entity.Property(e => e.BoothLabel).HasMaxLength(50);
            entity.Property(e => e.StartDate).IsRequired();
            entity.Property(e => e.EndDate).IsRequired();
            entity.Property(e => e.RetentionPolicyDays)
                .HasDefaultValue(3);
            entity.Property(e => e.QrSlug).IsRequired().HasMaxLength(40);
            entity.HasIndex(e => e.QrSlug).IsUnique();
            entity.Property(e => e.IsActive).HasDefaultValue(true);

            entity.HasOne(e => e.Vendor)
                .WithMany(v => v.Events)
                .HasForeignKey(e => e.VendorId)
                .OnDelete(DeleteBehavior.Cascade);

            entity.HasIndex(e => new { e.VendorId, e.IsActive }).HasDatabaseName("IX_Event_Vendor");

            // Tenant-scoped query filter (named)
            entity.HasQueryFilter("TenantFilter", e => CurrentVendorId == null || e.VendorId == CurrentVendorId);

            entity.Property(e => e.CreatedAt)
                .HasDefaultValueSql("SYSUTCDATETIME()")
                .ValueGeneratedOnAdd();
        });

        // ── AttendeeEventProfile ──────────────────────────────────────────
        modelBuilder.Entity<AttendeeEventProfile>(entity =>
        {
            entity.HasKey(e => e.AttendeeId);

            entity.Property(e => e.AttendeeId)
                .HasDefaultValueSql("NEWSEQUENTIALID()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.FirstName).IsRequired().HasMaxLength(60);
            entity.Property(e => e.LastInitial).IsRequired().IsFixedLength().HasMaxLength(1);
            entity.Property(e => e.EmailEncrypted).HasColumnType("VARBINARY(512)");
            entity.Property(e => e.PhoneEncrypted).HasColumnType("VARBINARY(256)");
            entity.Property(e => e.PreferredChannel).IsRequired();
            entity.Property(e => e.AgeConfirmed).IsRequired();

            entity.Property(e => e.SelfServiceToken)
                .HasDefaultValueSql("NEWID()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.CreatedAt)
                .HasDefaultValueSql("SYSUTCDATETIME()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.ExpiresAt).IsRequired();
            entity.Property(e => e.PurgedAt);

            entity.HasOne(e => e.Event)
                .WithMany(ev => ev.Attendees)
                .HasForeignKey(e => e.EventId)
                .OnDelete(DeleteBehavior.Cascade);

            entity.HasIndex(e => e.EventId).HasDatabaseName("IX_Attendee_Event");

            // Filtered index: only rows where PurgedAt IS NULL
            entity.HasIndex(e => e.ExpiresAt)
                .HasDatabaseName("IX_Attendee_Expiry")
                .HasFilter("[PurgedAt] IS NULL");
        });

        // ── CardCatalog ───────────────────────────────────────────────────
        modelBuilder.Entity<CardCatalog>(entity =>
        {
            entity.HasKey(e => e.CardId);

            entity.Property(e => e.CardId).IsRequired().HasMaxLength(40);
            entity.Property(e => e.Name).IsRequired().HasMaxLength(120);
            entity.Property(e => e.SetName).IsRequired().HasMaxLength(120);
            entity.Property(e => e.CollectorNumber).IsRequired().HasMaxLength(20);
            entity.Property(e => e.Rarity).HasMaxLength(60);
            entity.Property(e => e.ImageUrlSmall).HasMaxLength(400);
            entity.Property(e => e.SourceUpdatedAt).IsRequired();

            entity.HasIndex(e => e.Name).HasDatabaseName("IX_Card_Name");
        });

        // ── WishlistItem ──────────────────────────────────────────────────
        modelBuilder.Entity<WishlistItem>(entity =>
        {
            entity.HasKey(e => e.WishlistItemId);

            entity.Property(e => e.WishlistItemId)
                .HasDefaultValueSql("NEWSEQUENTIALID()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.FreeTextCard).HasMaxLength(200);
            entity.Property(e => e.Variant).HasMaxLength(60);
            entity.Property(e => e.DesiredCondition).HasMaxLength(30);
            entity.Property(e => e.GradedPreference).HasDefaultValue(0);
            entity.Property(e => e.BudgetMin).HasColumnType("DECIMAL(10,2)");
            entity.Property(e => e.BudgetMax).HasColumnType("DECIMAL(10,2)");
            entity.Property(e => e.Notes).HasMaxLength(400);
            entity.Property(e => e.Status).HasDefaultValue(1);

            entity.HasOne(e => e.Attendee)
                .WithMany(a => a.WishlistItems)
                .HasForeignKey(e => e.AttendeeId)
                .OnDelete(DeleteBehavior.Cascade);

            entity.HasOne(e => e.Card)
                .WithMany(c => c.WishlistItems)
                .HasForeignKey(e => e.CardId)
                .OnDelete(DeleteBehavior.SetNull);

            entity.HasIndex(e => e.AttendeeId).HasDatabaseName("IX_Wishlist_Attendee");
            entity.HasIndex(e => e.Status)
                .HasDatabaseName("IX_Wishlist_Status")
                .IncludeProperties(nameof(WishlistItem.CardId), nameof(WishlistItem.AttendeeId));

            entity.Property(e => e.CreatedAt)
                .HasDefaultValueSql("SYSUTCDATETIME()")
                .ValueGeneratedOnAdd();
        });

        // ── ConsentRecord ─────────────────────────────────────────────────
        modelBuilder.Entity<ConsentRecord>(entity =>
        {
            entity.HasKey(e => e.ConsentId);

            entity.Property(e => e.ConsentId)
                .HasDefaultValueSql("NEWSEQUENTIALID()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.ConsentType).IsRequired();
            entity.Property(e => e.ConsentTextSnapshot).IsRequired().HasMaxLength(1000);

            entity.HasOne(e => e.Attendee)
                .WithMany(a => a.Consents)
                .HasForeignKey(e => e.AttendeeId)
                .OnDelete(DeleteBehavior.Cascade);

            entity.HasIndex(e => new { e.AttendeeId, e.ConsentType }).HasDatabaseName("IX_Consent_Attendee");

            entity.Property(e => e.ConsentedAt)
                .HasDefaultValueSql("SYSUTCDATETIME()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.RevokedAt);
        });

        // ── NotificationLog ───────────────────────────────────────────────
        modelBuilder.Entity<NotificationLog>(entity =>
        {
            entity.HasKey(e => e.NotificationId);

            entity.Property(e => e.NotificationId)
                .HasDefaultValueSql("NEWSEQUENTIALID()")
                .ValueGeneratedOnAdd();

            entity.Property(e => e.Channel).IsRequired();
            entity.Property(e => e.TemplateKey).IsRequired().HasMaxLength(60);
            entity.Property(e => e.SentAt);
            entity.Property(e => e.DeliveryStatus).IsRequired().HasMaxLength(30).HasDefaultValue("queued");
            entity.Property(e => e.ProviderMessageId).HasMaxLength(120);

            entity.HasOne(e => e.WishlistItem)
                .WithMany(w => w.Notifications)
                .HasForeignKey(e => e.WishlistItemId)
                .OnDelete(DeleteBehavior.Cascade);

            entity.Property(e => e.CreatedAt)
                .HasDefaultValueSql("SYSUTCDATETIME()")
                .ValueGeneratedOnAdd();
        });

        // ── FunnelEvent ───────────────────────────────────────────────────
        modelBuilder.Entity<FunnelEvent>(entity =>
        {
            entity.HasKey(e => e.FunnelEventId);

            entity.Property(e => e.EventId).IsRequired();
            entity.Property(e => e.Stage).IsRequired();
            entity.Property(e => e.SessionId).IsRequired().HasMaxLength(64);

            entity.HasOne(e => e.Event)
                .WithMany(ev => ev.FunnelEvents)
                .HasForeignKey(e => e.EventId)
                .OnDelete(DeleteBehavior.Cascade);

            entity.HasIndex(e => new { e.EventId, e.Stage }).HasDatabaseName("IX_Funnel_Event");

            entity.Property(e => e.OccurredAt)
                .HasDefaultValueSql("SYSUTCDATETIME()")
                .ValueGeneratedOnAdd();
        });
    }
}
