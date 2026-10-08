from django.db import models
from django.conf import settings
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
import datetime

def story_expiry():
    return timezone.now() + datetime.timedelta(hours=24)

class Story(models.Model):
    MEDIA_TYPE_CHOICES = [
        ('image', 'Image'),
        ('video', 'Video'),
    ]

    user       = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='stories'
    )
    media      = models.FileField(upload_to='stories/')
    media_type = models.CharField(max_length=10, choices=MEDIA_TYPE_CHOICES, default='image')
    caption    = models.TextField(blank=True, null=True)

    # ── music fields ──────────────────────────────────────
    music_title      = models.CharField(max_length=200, blank=True, null=True)
    music_artist     = models.CharField(max_length=200, blank=True, null=True)
    music_url        = models.URLField(max_length=500, blank=True, null=True)
    music_art        = models.URLField(max_length=500, blank=True, null=True)
    music_start_time = models.FloatField(default=0, blank=True, null=True)
    music_duration   = models.IntegerField(default=15, blank=True, null=True)
    story_duration   = models.FloatField(default=9, blank=True, null=True)  # seconds
    music_lyrics_url = models.URLField(max_length=500, blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=story_expiry)
    is_active  = models.BooleanField(default=True)

    # CHANGED — marks seeded placeholder stories (see the
    # seed_demo_stories management command). Demo stories never expire
    # and always sort after real users' stories in the feed. Never set
    # this from user-facing upload serializers.
    is_demo    = models.BooleanField(default=False, db_index=True)

    caption_x = models.FloatField(
        blank=True, null=True,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
    )  # centre of the caption, 0 = left edge, 1 = right edge
    caption_y = models.FloatField(
        blank=True, null=True,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
    )
    objects = models.Manager()

    def is_expired(self):
        # CHANGED — demo stories are never expired.
        if self.is_demo:
            return False
        return timezone.now() > self.expires_at

    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = timezone.now() + datetime.timedelta(hours=24)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username}'s story - {self.created_at}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Story'
        verbose_name_plural = 'Stories'


class StoryView(models.Model):
    story  = models.ForeignKey(Story, on_delete=models.CASCADE, related_name='views')
    viewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='story_views'
    )
    viewed_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()

    class Meta:
        unique_together = ('story', 'viewer')

    def __str__(self):
        return f"{self.viewer.username} viewed {self.story}"