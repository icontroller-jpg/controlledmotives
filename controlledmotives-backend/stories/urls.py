from django.urls import path
from .views import (
    StoryListCreateView,
    StoryDetailView,
    StoryViewTrackView,
    MyStoriesView,
    StoryFeedView,
    upload_story,
    mark_viewed,
    delete_story,
test_story_upload,
itunes_search,
    genius_search,
)

urlpatterns = [
    path('',                        StoryListCreateView.as_view(), name='story-list-create'),
    path('feed/',                   StoryFeedView.as_view(),       name='story-feed'),
    path('mine/',                   MyStoriesView.as_view(),       name='my-stories'),
    path('upload/',                 upload_story),
    path('<int:story_id>/view/',    mark_viewed),
    path('<int:story_id>/delete/',  delete_story),
    path('itunes-search/', itunes_search),
    path('genius-search/', genius_search),

    path('<int:pk>/',               StoryDetailView.as_view(),     name='story-detail'),
    path('test-upload/', test_story_upload),
]