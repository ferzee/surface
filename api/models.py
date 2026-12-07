from django.db import models


class User(models.Model):
    username = models.CharField(max_length=150, unique=True)
    email = models.CharField(max_length=254, unique=True)
    password_hash = models.TextField()
    bio = models.TextField(default='')
    location = models.TextField(default='')
    avatar_color = models.CharField(max_length=20, default='#0891b2')
    avatar = models.TextField(default='', blank=True)
    header_color = models.CharField(max_length=20, default='ocean')
    certifications = models.TextField(default='[]', blank=True)
    diving_since = models.IntegerField(null=True, blank=True)
    dive_school = models.TextField(default='', blank=True)
    notify_by_email = models.BooleanField(default=True)
    # Nearby discovery. home_lat/home_lng are stored rounded (see api/nearby.py)
    # and never returned by the API; others only ever see a distance band.
    home_area = models.CharField(max_length=100, default='', blank=True)
    home_lat = models.FloatField(null=True, blank=True)
    home_lng = models.FloatField(null=True, blank=True)
    disciplines = models.TextField(default='[]', blank=True)
    comfort_depth = models.IntegerField(null=True, blank=True)
    discoverable = models.BooleanField(default=True)
    # When the user confirmed the minimum age at sign-up (null for older accounts).
    age_confirmed_at = models.DateTimeField(null=True, blank=True)
    # Part of every sign-in token; bumping it (password reset) signs out all devices.
    token_version = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.username

    class Meta:
        db_table = 'users'


class BuddyRequest(models.Model):
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_requests', db_column='sender_id')
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_requests', db_column='receiver_id')
    STATUS_CHOICES = [('pending', 'Pending'), ('accepted', 'Accepted'), ('rejected', 'Rejected')]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'buddy_requests'
        unique_together = [('sender', 'receiver')]


class Dive(models.Model):
    DISCIPLINES = [('static', 'Static'), ('dynamic', 'Dynamic'), ('depth', 'Depth')]
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column='user_id')
    discipline = models.CharField(max_length=20, choices=DISCIPLINES)
    value = models.FloatField()
    notes = models.TextField(default='')
    dive_date = models.DateField()
    location = models.TextField(default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'dives'


class Post(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column='user_id')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'posts'


class PostLike(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, db_column='post_id')
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column='user_id')

    class Meta:
        db_table = 'post_likes'
        unique_together = [('post', 'user')]


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, db_column='post_id')
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column='user_id')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'comments'


class Event(models.Model):
    creator = models.ForeignKey(User, on_delete=models.CASCADE, db_column='creator_id')
    title = models.TextField()
    description = models.TextField(default='')
    location = models.TextField(default='')
    event_date = models.DateTimeField()
    discipline = models.CharField(max_length=20, null=True, blank=True)
    max_participants = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'events'


class EventParticipant(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, db_column='event_id')
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column='user_id')
    status = models.CharField(max_length=20, default='going')

    class Meta:
        db_table = 'event_participants'
        unique_together = [('event', 'user')]


class Message(models.Model):
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages', db_column='sender_id')
    receiver = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages', db_column='receiver_id')
    content = models.TextField()
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'messages'


class Notification(models.Model):
    TYPE_CHOICES = [
        ('buddy_request', 'Buddy Request'),
        ('buddy_accepted', 'Buddy Accepted'),
        ('like', 'Like'),
        ('comment', 'Comment'),
        ('buddy_post_reply', 'Buddy Post Reply'),
    ]
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications', db_column='recipient_id')
    actor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='triggered_notifications', db_column='actor_id')
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, null=True, blank=True, db_column='post_id')
    buddy_request = models.ForeignKey(BuddyRequest, on_delete=models.SET_NULL, null=True, blank=True, db_column='buddy_request_id')
    buddy_post = models.ForeignKey('BuddyPost', on_delete=models.CASCADE, null=True, blank=True, db_column='buddy_post_id')
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications'


# ── Nearby discovery ─────────────────────────────────────────────────────────

class DiveSpot(models.Model):
    KINDS = [('sea', 'Sea'), ('pool', 'Pool'), ('lake', 'Lake'), ('quarry', 'Quarry')]
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, choices=KINDS, default='sea')
    lat = models.FloatField()
    lng = models.FloatField()
    country = models.CharField(max_length=80, default='', blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, db_column='created_by_id')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    class Meta:
        db_table = 'dive_spots'
        indexes = [models.Index(fields=['lat', 'lng'])]


class UserSpot(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='home_spots', db_column='user_id')
    spot = models.ForeignKey(DiveSpot, on_delete=models.CASCADE, related_name='divers', db_column='spot_id')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'user_spots'
        unique_together = [('user', 'spot')]


class BuddyPost(models.Model):
    DISCIPLINES = [('static', 'Static'), ('dynamic', 'Dynamic'), ('depth', 'Depth')]
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='buddy_posts', db_column='author_id')
    spot = models.ForeignKey(DiveSpot, on_delete=models.CASCADE, related_name='buddy_posts', db_column='spot_id')
    dive_date = models.DateField()
    discipline = models.CharField(max_length=20, choices=DISCIPLINES)
    target_depth = models.IntegerField(null=True, blank=True)
    note = models.TextField(default='', blank=True)
    closed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'buddy_posts'
        indexes = [models.Index(fields=['dive_date', 'closed'])]


class BuddyPostReply(models.Model):
    post = models.ForeignKey(BuddyPost, on_delete=models.CASCADE, related_name='replies', db_column='post_id')
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column='user_id')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'buddy_post_replies'
        unique_together = [('post', 'user')]


class Block(models.Model):
    blocker = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blocks_made', db_column='blocker_id')
    blocked = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blocks_received', db_column='blocked_id')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'blocks'
        unique_together = [('blocker', 'blocked')]


# ── Reports ──────────────────────────────────────────────────────────────────

class Report(models.Model):
    """A member reporting another member, a post, a comment or a message.

    The reported text and username are copied in, so the report stays readable
    after the content or either account is deleted.
    """
    REASONS = [
        ('unsafe', 'Encourages unsafe diving'),
        ('harassment', 'Harassment or threats'),
        ('fake', 'Fake profile or false claims'),
        ('spam', 'Spam or scam'),
        ('privacy', 'Shares private information'),
        ('other', 'Something else'),
    ]
    KINDS = [('user', 'Profile'), ('post', 'Post'), ('comment', 'Comment'), ('message', 'Message')]
    STATUSES = [('open', 'Open'), ('resolved', 'Resolved'), ('dismissed', 'Dismissed')]
    reporter = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='reports_made', db_column='reporter_id')
    reported_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name='reports_received', db_column='reported_user_id')
    reported_username = models.CharField(max_length=150, default='', blank=True)
    kind = models.CharField(max_length=10, choices=KINDS)
    object_id = models.IntegerField(null=True, blank=True)
    content = models.TextField(default='', blank=True)
    reason = models.CharField(max_length=20, choices=REASONS)
    details = models.TextField(default='', blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default='open')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'reports'
        ordering = ['-created_at']


class PasswordResetRequest(models.Model):
    """One "forgot password" request, kept for a day to rate-limit them.

    The email address and IP address are stored only as keyed hashes.
    """
    email_hash = models.CharField(max_length=64, db_index=True)
    ip_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'password_reset_requests'
