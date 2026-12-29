from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.contenttypes.models import ContentType
from .models import (
    Artwork, DrawingArt, Artist, Flower, ArtType,
    AestheticMoment, Like, Notification, Rating,
    VirtualInteractiveArt, Feedback, PostImage, Post, Follow,
    Plan, SubscriptionPlan, UserSubscription, CustomUser, InvitationRequest
)


class OptimizedAdmin(admin.ModelAdmin):
    def changeform_view(self, request, *args, **kwargs):
        ContentType.objects.all()
        return super().changeform_view(request, *args, **kwargs)

    def changelist_view(self, request, *args, **kwargs):
        ContentType.objects.all()
        return super().changelist_view(request, *args, **kwargs)


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ['username', 'email', 'plan', 'is_artist', 'is_collector', 'is_staff']
    list_filter  = ['plan', 'is_artist', 'is_collector', 'is_staff']
    actions      = ['make_artist']

    fieldsets = UserAdmin.fieldsets + (
        ('Custom Profile', {
            'fields': (
                'is_artist',
                'is_collector',
                'plan',
                'plan_expires_at',
                'profile_image_url',
                'wallet_address',
                'stripe_customer_id',
                'google_id',
                'is_verified',
            )
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Custom Profile', {
            'fields': (
                'email',
                'is_artist',
                'is_collector',
                'plan',
            )
        }),
    )

    def make_artist(self, request, queryset):
        created = 0
        for user in queryset:
            user.is_artist = True
            user.save()
            _, new = Artist.objects.get_or_create(
                user=user,
                defaults={'category': 'upcoming'}
            )
            if new:
                created += 1
        self.message_user(
            request,
            f'{queryset.count()} user(s) marked as artist. {created} new Artist profile(s) created.'
        )
    make_artist.short_description = 'Mark selected users as artists'


    def changeform_view(self, request, *args, **kwargs):
        ContentType.objects.all()
        return super().changeform_view(request, *args, **kwargs)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related(
            'notifications', 'sent_notifications',
            'following', 'followers',
            'post_set',
        )

@admin.register(Artist)
class ArtistAdmin(OptimizedAdmin):
    list_display        = ['user', 'category', 'medium', 'is_featured', 'is_major', 'is_trending', 'created_at']
    list_select_related = ['user']
    list_filter         = ['category', 'medium', 'is_featured', 'is_major', 'is_trending']
    list_editable       = ['category', 'is_featured', 'is_major', 'is_trending']
    search_fields       = ['user__username', 'user__email', 'bio']
    raw_id_fields       = ['user']


@admin.register(Like)
class LikeAdmin(OptimizedAdmin):
    list_display        = ['user', 'post', 'created_at']
    list_select_related = ['user', 'post']


@admin.register(Notification)
class NotificationAdmin(OptimizedAdmin):
    list_display        = ['user', 'actor', 'notif_type', 'read', 'created_at']
    list_select_related = ['user', 'actor', 'post', 'artwork']
    list_filter         = ['notif_type', 'read']


@admin.register(Rating)
class RatingAdmin(OptimizedAdmin):
    list_display        = ['user', 'value', 'created_at']
    list_select_related = ['user']


@admin.register(Post)
class PostAdmin(OptimizedAdmin):
    list_display        = ['title', 'user', 'is_active', 'is_nft', 'created_at']
    list_select_related = ['user']
    list_filter         = ['is_active', 'is_nft', 'is_for_sale']


@admin.register(PostImage)
class PostImageAdmin(OptimizedAdmin):
    list_display        = ['post', 'order']
    list_select_related = ['post']


@admin.register(Follow)
class FollowAdmin(OptimizedAdmin):
    list_display        = ['follower', 'following', 'created_at']
    list_select_related = ['follower', 'following']


@admin.register(Artwork)
class ArtworkAdmin(OptimizedAdmin):
    list_display        = ['title', 'artist', 'art_type', 'is_for_sale', 'is_nft', 'created_at']
    list_select_related = ['artist']
    list_filter         = ['art_type', 'is_for_sale', 'is_nft', 'is_featured', 'is_trending']



@admin.register(DrawingArt)
class DrawingArtAdmin(OptimizedAdmin):
    list_display        = ['title', 'user', 'art_type', 'is_for_sale', 'created_at']
    list_select_related = ['user', 'artist']
    list_filter         = ['art_type', 'is_for_sale', 'is_nft']


@admin.register(VirtualInteractiveArt)
class VirtualInteractiveArtAdmin(OptimizedAdmin):
    list_display        = ['title', 'artist', 'is_for_sale', 'is_nft', 'created_at']
    list_select_related = ['artist']
    list_filter         = ['is_for_sale', 'is_nft', 'is_featured']


@admin.register(AestheticMoment)
class AestheticMomentAdmin(OptimizedAdmin):
    list_display        = ['user', 'created_at']
    list_select_related = ['user']


@admin.register(UserSubscription)
class UserSubscriptionAdmin(OptimizedAdmin):
    list_display        = ['user', 'plan', 'is_active', 'start_date', 'end_date']
    list_select_related = ['user', 'plan']
    list_filter         = ['is_active']


@admin.register(Feedback)
class FeedbackAdmin(OptimizedAdmin):
    list_display        = ['user', 'rating', 'source', 'is_flagged', 'is_visible', 'created_at']
    list_select_related = ['user']
    list_filter         = ['rating', 'source', 'is_flagged', 'is_visible']


@admin.register(Plan)
class PlanAdmin(OptimizedAdmin):
    list_display = ['name', 'price']


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(OptimizedAdmin):
    list_display = ['name', 'price', 'duration_days', 'created_at']


@admin.register(ArtType)
class ArtTypeAdmin(OptimizedAdmin):
    list_display = ['label']


@admin.register(Flower)
class FlowerAdmin(OptimizedAdmin):
    list_display = ['count']


from .models import ReferralVisit, ShareEvent


@admin.register(ShareEvent)
class ShareEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "object_id", "channel", "ref")
    list_filter = ("kind", "channel")
    search_fields = ("object_id", "ref", "visitor_id")
    date_hierarchy = "created_at"


@admin.register(ReferralVisit)
class ReferralVisitAdmin(admin.ModelAdmin):
    list_display = ("created_at", "ref", "channel", "landing_path")
    list_filter = ("channel", "campaign")
    search_fields = ("ref", "landing_path", "visitor_id")
    date_hierarchy = "created_at"


@admin.register(InvitationRequest)
class InvitationRequestAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "email", "interest")
    readonly_fields = ("created_at", "reviewed_at", "reviewed_by")