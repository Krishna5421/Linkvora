from django.urls import path

from . import api_views

urlpatterns = [
    path("keys/", api_views.APIKeyListCreateAPI.as_view(), name="api_keys"),
    path("keys/<int:key_id>/", api_views.APIKeyDetailAPI.as_view(), name="api_key_detail"),
    path("webhooks/", api_views.WebhookListCreateAPI.as_view(), name="api_webhooks"),
    path("webhooks/<int:webhook_id>/", api_views.WebhookDetailAPI.as_view(), name="api_webhook_detail"),
    path("webhooks/<int:webhook_id>/test/", api_views.WebhookTestAPI.as_view(), name="api_webhook_test"),
    path(
        "webhooks/<int:webhook_id>/deliveries/",
        api_views.WebhookDeliveriesAPI.as_view(),
        name="api_webhook_deliveries",
    ),
    path(
        "webhook-deliveries/<int:delivery_id>/retry/",
        api_views.WebhookRetryAPI.as_view(),
        name="api_webhook_retry",
    ),
]
