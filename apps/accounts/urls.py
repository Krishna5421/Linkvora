from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("verify-email/", views.verify_otp_view, name="verify_otp"),
    path("verify-email/resend/", views.resend_otp, name="resend_otp"),
    path("verify-email/change/", views.change_email, name="change_email"),
    path("verify-email/<str:token>/", views.verify_email, name="verify_email"),
    path("verify-email/resend-legacy/", views.resend_verification, name="resend_verification"),
    path(
        "settings/profile/email/verify/",
        views.verify_email_change,
        name="verify_email_change",
    ),
    path(
        "settings/profile/email/resend/",
        views.resend_email_change,
        name="resend_email_change",
    ),
    path(
        "settings/profile/email/cancel/",
        views.cancel_email_change,
        name="cancel_email_change",
    ),
    # Password reset (Django's audited implementation, Linkvora templates)
    path(
        "password-reset/",
        views.PasswordResetGateView.as_view(
            template_name="accounts/password_reset.html",
            form_class=views.StyledPasswordResetForm,
            success_url=reverse_lazy("accounts:password_reset_sent"),
            extra_context={"page_title": "Reset your password — Linkvora", "body_class": "page-auth"},
        ),
        name="password_reset",
    ),
    path(
        "password-reset/sent/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="accounts/password_reset_sent.html",
            extra_context={"page_title": "Check your inbox — Linkvora", "body_class": "page-auth"},
        ),
        name="password_reset_sent",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password_reset_confirm.html",
            form_class=views.StyledSetPasswordForm,
            success_url=reverse_lazy("accounts:password_reset_complete"),
            extra_context={"page_title": "Choose a new password — Linkvora", "body_class": "page-auth"},
        ),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="accounts/password_reset_complete.html",
            extra_context={"page_title": "Password updated — Linkvora", "body_class": "page-auth"},
        ),
        name="password_reset_complete",
    ),
    # Settings
    path("settings/profile/", views.profile, name="profile"),
    path("settings/preferences/", views.preferences, name="preferences"),
    path("settings/security/", views.security, name="security"),
    path("settings/security/password/", views.change_password, name="change_password"),
    path(
        "settings/security/sessions/<str:session_key>/terminate/",
        views.terminate_session,
        name="terminate_session",
    ),
    path("settings/security/delete/", views.delete_account, name="delete_account"),
]
