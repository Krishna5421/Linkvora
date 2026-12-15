"""Account forms with inline, human-friendly validation."""

import re

from django import forms
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError

from .constants import RESERVED_USERNAMES
from .models import User

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,30}$")


class StyledForm(forms.Form):
    """Applies Linkvora's input classes to every widget automatically."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.Textarea):
                widget.attrs.setdefault("class", "textarea")
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault("class", "select")
            elif isinstance(
                widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)
            ):
                continue
            else:
                widget.attrs.setdefault("class", "input")


class RegisterForm(StyledForm):
    full_name = forms.CharField(
        max_length=150,
        label="Full name",
        widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": "Ada Lovelace"}),
    )
    username = forms.CharField(
        max_length=30,
        label="Username",
        widget=forms.TextInput(attrs={"autocomplete": "username", "placeholder": "ada"}),
    )
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "you@example.com"}),
    )
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "placeholder": "At least 8 characters"}),
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "placeholder": "Repeat your password"}),
    )
    terms = forms.BooleanField(
        label="I agree to the Terms of Service and Privacy Policy",
        error_messages={"required": "Please accept the terms to create an account."},
    )

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if not USERNAME_RE.match(username):
            raise ValidationError("Use 3–30 letters, numbers or underscores. No spaces or symbols.")
        if username.lower() in RESERVED_USERNAMES:
            raise ValidationError("That username is reserved. Please pick another one.")
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("That username is already taken.")
        return username

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", "Passwords don't match. Please retype them.")
        if password1:
            stub = User(
                username=cleaned.get("username", ""),
                email=cleaned.get("email", ""),
                full_name=cleaned.get("full_name", ""),
            )
            try:
                password_validation.validate_password(password1, stub)
            except ValidationError as exc:
                self.add_error("password1", list(exc.messages))
        return cleaned

    def save(self) -> User:
        data = self.cleaned_data
        user = User.objects.create_user(
            username=data["username"],
            email=data["email"],
            password=data["password1"],
            full_name=data["full_name"].strip(),
        )
        return user


class LoginForm(StyledForm):
    identifier = forms.CharField(
        label="Email or username",
        widget=forms.TextInput(attrs={"autocomplete": "username", "placeholder": "you@example.com"}),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "placeholder": "Your password"}),
    )
    remember = forms.BooleanField(required=False, label="Keep me signed in")


class ProfileForm(StyledForm):
    full_name = forms.CharField(max_length=150, required=False, label="Full name")
    username = forms.CharField(max_length=30, label="Username")
    email = forms.EmailField(label="Email")
    bio = forms.CharField(
        required=False,
        max_length=280,
        label="Short bio",
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": 280, "placeholder": "A line about you or your brand."}),
    )

    def __init__(self, *args, user: User, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            from apps.biopages.models import BioPage

            page = BioPage.objects.filter(owner=user).first()
            self.initial = {
                "full_name": user.full_name,
                "username": user.username,
                "email": user.email,
                "bio": page.bio if page else "",
            }

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if not USERNAME_RE.match(username):
            raise ValidationError("Use 3–30 letters, numbers or underscores.")
        if username.lower() in RESERVED_USERNAMES and username.lower() != self.user.username.lower():
            raise ValidationError("That username is reserved.")
        if User.objects.filter(username__iexact=username).exclude(pk=self.user.pk).exists():
            raise ValidationError("That username is already taken.")
        return username

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if email == (self.user.email or "").lower():
            return self.user.email
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise ValidationError("Another account already uses this email.")
        # A pending address belongs to another account until it is verified.
        if (
            User.objects.filter(pending_email__iexact=email)
            .exclude(pk=self.user.pk)
            .exists()
        ):
            raise ValidationError("That email is already waiting for verification on another account.")
        return email

    @property
    def requested_email(self) -> str:
        """The submitted address, even before the form is saved."""
        if self.is_bound and self.data.get("email"):
            return self.data.get("email", "").strip().lower()
        return (self.initial.get("email") or "").strip().lower()

    def save(self):
        """Save profile fields only. Email changes go through OTP verification."""
        data = self.cleaned_data
        self.user.full_name = data.get("full_name", "").strip()
        self.user.username = data["username"]
        self.user.save(update_fields=["full_name", "username"])
        return self.user


class ChangeEmailForm(StyledForm):
    """Used while an account still waits for its first verification."""

    email = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "placeholder": "you@example.com"}
        ),
    )

    def __init__(self, *args, user: User, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial = {"email": user.email}

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise ValidationError("Another account already uses this email.")
        if (
            User.objects.filter(pending_email__iexact=email)
            .exclude(pk=self.user.pk)
            .exists()
        ):
            raise ValidationError("That email is already waiting for verification on another account.")
        return email


class PreferencesForm(StyledForm):
    theme_preference = forms.ChoiceField(
        choices=User.Theme.choices, label="Theme", widget=forms.RadioSelect
    )
    animations_enabled = forms.BooleanField(required=False, label="Interface animations")
    email_notifications = forms.BooleanField(required=False, label="Email notifications")
    inapp_enabled = forms.BooleanField(required=False, label="In-app notifications")
    click_alerts = forms.BooleanField(required=False, label="Click alerts")
    expiry_alerts = forms.BooleanField(required=False, label="Expiration alerts")
    campaign_alerts = forms.BooleanField(required=False, label="Campaign activity")


class DeleteAccountForm(StyledForm):
    password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Your password"}))
    confirm = forms.BooleanField(
        label="I understand my links and analytics will be permanently deleted",
        error_messages={"required": "Please confirm that you understand this is permanent."},
    )

    def __init__(self, *args, user: User, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data.get("password") or ""
        if not self.user.check_password(password):
            raise ValidationError("That password is incorrect.")
        return password
