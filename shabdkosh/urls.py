from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from lexicon import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("", views.home, name="home"),
    path("word/<int:pk>/", views.entry_detail, name="entry_detail"),
    path("word/<int:pk>/voice/", views.play_voice, name="play_voice"),
    path("clip/<int:pk>/", views.play, name="play"),
    path("staff/login/", auth_views.LoginView.as_view(), name="login"),
    path("staff/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("staff/", views.workspace, name="workspace"),
    path("staff/import/", views.ingest, name="ingest"),
    path("staff/recordings/<int:pk>/audio/", views.recording_audio, name="recording_audio"),
    path("staff/review/", views.queue, name="queue"),
    path("staff/review/<int:pk>/", views.review, name="review"),
    path("staff/entries/", views.editor_entries, name="editor_entries"),
    path("staff/entries/new/", views.edit_entry, name="new_entry"),
    path("staff/entries/<int:pk>/", views.edit_entry, name="edit_entry"),
    path("staff/entries/<int:pk>/remove/", views.remove_entry, name="remove_entry"),
    path("staff/export/", views.export, name="export"),
    path("admin/", admin.site.urls),
]
