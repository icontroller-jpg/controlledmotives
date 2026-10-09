from django.urls import path
from .views import (
    StoryListCreateView,
    StoryDetailView,
    StoryViewTrackView,
    StoryViewersView,
    MyStoriesView,
    StoryFeedView,
    upload_story,
    mark_viewed,
    delete_story,
    StoryPublicFeedView,

itunes_search,
    genius_search,
)

urlpatterns = [
    path('',                        StoryListCreateView.as_view(), name='story-list-create'),
    path('feed/',                   StoryFeedView.as_view(),       name='story-feed'),
    path('mine/',                   MyStoriesView.as_view(),       name='my-stories'),
    path('upload/',                 upload_story),
    path('<int:story_id>/view/',    mark_viewed),
    path('stories/public/', StoryPublicFeedView.as_view(), name='story-public-feed'),
    path('<int:story_id>/delete/',  delete_story),
    path('itunes-search/', itunes_search),
    path('genius-search/', genius_search),
    path('<int:pk>/viewers/', StoryViewersView.as_view(), name='story-viewers'),
    path('<int:pk>/',               StoryDetailView.as_view(),     name='story-detail'),
]