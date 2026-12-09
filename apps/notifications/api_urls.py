from django.urls import path

from . import api_views

urlpatterns = [
    path("notifications/", api_views.NotificationListAPI.as_view(), name="api_notifications"),
    path(
        "notifications/read-all/",
        api_views.NotificationReadAllAPI.as_view(),
        name="api_notifications_read_all",
    ),
    path(
        "notifications/<int:notification_id>/read/",
        api_views.NotificationReadAPI.as_view(),
        name="api_notification_read",
    ),
    path(
        "notifications/<int:notification_id>/",
        api_views.NotificationDeleteAPI.as_view(),
        name="api_notification_delete",
    ),
]
