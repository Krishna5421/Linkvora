from django.urls import path

from . import adminpanel, views

app_name = "core"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("features/", views.features, name="features"),
    path("tools/", views.tools, name="tools"),
    path("about/", views.about, name="about"),
    path("privacy/", views.privacy, name="privacy"),
    path("terms/", views.terms, name="terms"),
    path("contact/", views.contact, name="contact"),
    path("healthz/", views.health, name="health"),
    path("report/", views.report_link, name="report"),
    # Staff administration
    path("admin-panel/", adminpanel.dashboard, name="admin_dashboard"),
    path("admin-panel/users/", adminpanel.users, name="admin_users"),
    path("admin-panel/users/<int:user_id>/action/", adminpanel.user_action, name="admin_user_action"),
    path("admin-panel/links/", adminpanel.links, name="admin_links"),
    path("admin-panel/links/<int:link_id>/action/", adminpanel.link_action, name="admin_link_action"),
    path("admin-panel/reports/", adminpanel.reports, name="admin_reports"),
    path("admin-panel/reports/<int:report_id>/action/", adminpanel.report_action, name="admin_report_action"),
    path("admin-panel/domains/", adminpanel.domains, name="admin_domains"),
    path("admin-panel/api-usage/", adminpanel.api_usage, name="admin_api_usage"),
    path("admin-panel/activity/", adminpanel.activity, name="admin_activity"),
    path("admin-panel/audit/", adminpanel.audit, name="admin_audit"),
]
