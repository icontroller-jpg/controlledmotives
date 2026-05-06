from django.contrib import admin
from .models import (
    Artwork, DrawingArt, Artist, Flower, ArtType,
    AestheticMoment, Like, Notification, Rating,
    VirtualInteractiveArt, Feedback, PostImage, Post, Follow
)
from .models import CustomUser

admin.site.register(PostImage)
admin.site.register(Post)
admin.site.register(Follow)
admin.site.register(CustomUser)
admin.site.register(Artwork)
admin.site.register(VirtualInteractiveArt)
admin.site.register(Feedback)
admin.site.register(ArtType)
admin.site.register(Artist)
admin.site.register(DrawingArt)
admin.site.register(Flower)
admin.site.register(AestheticMoment)
admin.site.register(Like)
admin.site.register(Notification)
admin.site.register(Rating)