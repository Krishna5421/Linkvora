"""Public forms: contact messages."""

from django import forms

CONTACT_CATEGORIES = [
    ("general", "General enquiries"),
    ("support", "Technical support"),
    ("abuse", "Report abuse"),
    ("security", "Security vulnerability disclosure"),
    ("feedback", "Feedback and suggestions"),
]

CONTACT_CATEGORY_LABELS = dict(CONTACT_CATEGORIES)


class ContactForm(forms.Form):
    """Message form for the public contact page.

    A hidden ``website`` field acts as a spam trap: people never see it, so a
    filled value means a bot. Rate limiting in the view is the second layer.
    """

    category = forms.ChoiceField(
        label="Topic",
        choices=[("", "Choose a topic")] + CONTACT_CATEGORIES,
        error_messages={
            "required": "Choose the topic that fits your message.",
            "invalid_choice": "Choose one of the listed topics.",
        },
        widget=forms.Select(attrs={"class": "select"}),
    )
    name = forms.CharField(
        label="Your name",
        max_length=120,
        error_messages={"required": "Tell us your name so we know who to reply to."},
        widget=forms.TextInput(
            attrs={
                "class": "input",
                "autocomplete": "name",
                "placeholder": "Ada Lovelace",
            }
        ),
    )
    email = forms.EmailField(
        label="Email address",
        max_length=254,
        error_messages={
            "required": "Enter an email address so we can reply.",
            "invalid": "Enter a valid email address, such as name@example.com.",
        },
        widget=forms.EmailInput(
            attrs={
                "class": "input",
                "autocomplete": "email",
                "placeholder": "you@example.com",
            }
        ),
    )
    message = forms.CharField(
        label="Message",
        min_length=10,
        max_length=5000,
        error_messages={
            "required": "Write a short message so we can help.",
            "min_length": "Please add a little more detail (at least 10 characters).",
            "max_length": "Keep your message under 5000 characters.",
        },
        widget=forms.Textarea(
            attrs={
                "class": "textarea",
                "rows": 6,
                "maxlength": 5000,
                "placeholder": "Tell us what you need help with. Include a short link or alias if it helps.",
            }
        ),
    )
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))
