from django.contrib import admin
from .models import User, BuddyRequest, Dive, Post, PostLike, Comment, Event, EventParticipant


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('username', 'email', 'location', 'created_at')
    search_fields = ('username', 'email')


@admin.register(BuddyRequest)
class BuddyRequestAdmin(admin.ModelAdmin):
    list_display = ('sender', 'receiver', 'status', 'created_at')
    list_filter = ('status',)
    list_editable = ('status',)


@admin.register(Dive)
class DiveAdmin(admin.ModelAdmin):
    list_display = ('user', 'discipline', 'value', 'dive_date', 'location')
    list_filter = ('discipline',)
    search_fields = ('user__username',)


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('user', 'content', 'created_at')
    search_fields = ('user__username', 'content')


@admin.register(PostLike)
class PostLikeAdmin(admin.ModelAdmin):
    list_display = ('post', 'user')


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('post', 'user', 'content', 'created_at')
    search_fields = ('user__username', 'content')


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'creator', 'discipline', 'event_date', 'location', 'max_participants')
    list_filter = ('discipline',)
    search_fields = ('title', 'creator__username')


@admin.register(EventParticipant)
class EventParticipantAdmin(admin.ModelAdmin):
    list_display = ('event', 'user', 'status')
    list_filter = ('status',)


from .models import Block, BuddyPost, BuddyPostReply, DiveSpot, UserSpot  # noqa: E402


@admin.register(DiveSpot)
class DiveSpotAdmin(admin.ModelAdmin):
    list_display = ('name', 'kind', 'country', 'lat', 'lng', 'created_by', 'created_at')
    list_filter = ('kind',)
    search_fields = ('name', 'country')


@admin.register(UserSpot)
class UserSpotAdmin(admin.ModelAdmin):
    list_display = ('user', 'spot', 'created_at')
    search_fields = ('user__username', 'spot__name')


@admin.register(BuddyPost)
class BuddyPostAdmin(admin.ModelAdmin):
    list_display = ('author', 'spot', 'dive_date', 'discipline', 'closed', 'created_at')
    list_filter = ('discipline', 'closed')
    search_fields = ('author__username', 'spot__name', 'note')


@admin.register(BuddyPostReply)
class BuddyPostReplyAdmin(admin.ModelAdmin):
    list_display = ('post', 'user', 'created_at')


@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    list_display = ('blocker', 'blocked', 'created_at')
    search_fields = ('blocker__username', 'blocked__username')


from .models import Report  # noqa: E402


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'status', 'reason', 'kind', 'reported_username', 'reporter', 'short_content')
    list_filter = ('status', 'reason', 'kind')
    list_editable = ('status',)
    search_fields = ('reported_username', 'reporter__username', 'content', 'details')
    readonly_fields = ('reporter', 'reported_user', 'reported_username', 'kind', 'object_id',
                       'content', 'reason', 'details', 'created_at')

    @admin.display(description='Content')
    def short_content(self, obj):
        return (obj.content[:80] + '…') if len(obj.content) > 80 else obj.content
