"""Forms with strict server-side validation and password suggestion helper."""
import re
import secrets
import string

from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError

User = get_user_model()

USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9_]{3,20}$")


def generate_strong_password(length: int = 14) -> str:
    """Generate a readable, strong password meeting all AuraCast rules."""
    symbols = "!@#$%&*"
    guaranteed = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice(symbols),
    ]
    pool = string.ascii_letters + string.digits + symbols
    rest = [secrets.choice(pool) for _ in range(max(length - len(guaranteed), 8))]
    chars = guaranteed + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


class SignUpForm(forms.Form):
    """Custom sign-up form validating username, email, and matching strong password."""

    username = forms.CharField(
        max_length=20,
        required=True,
        error_messages={"required": "Please enter a username."},
        widget=forms.TextInput(attrs={
            "id": "id_username",
            "placeholder": "e.g. alex_weather",
            "autocomplete": "username",
        }),
    )
    email = forms.EmailField(
        required=True,
        error_messages={
            "required": "Please enter your email address.",
            "invalid": "Please enter a valid email address (e.g. name@example.com).",
        },
        widget=forms.EmailInput(attrs={
            "id": "id_email",
            "placeholder": "you@example.com",
            "autocomplete": "email",
        }),
    )
    password = forms.CharField(
        required=True,
        error_messages={"required": "Please create a password."},
        widget=forms.PasswordInput(attrs={
            "id": "id_password",
            "placeholder": "Minimum 8 characters with letter & number",
            "autocomplete": "new-password",
        }),
    )
    confirm_password = forms.CharField(
        required=True,
        error_messages={"required": "Please confirm your password."},
        widget=forms.PasswordInput(attrs={
            "id": "id_confirm_password",
            "placeholder": "Re-enter your password",
            "autocomplete": "new-password",
        }),
    )

    def clean_username(self) -> str:
        username = (self.cleaned_data.get("username") or "").strip()
        if not USERNAME_REGEX.match(username):
            raise ValidationError(
                "Username must be 3–20 characters and contain only letters, numbers, or underscores."
            )
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("That username is already taken. Please choose another one.")
        return username

    def clean_email(self) -> str:
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean_password(self) -> str:
        password = self.cleaned_data.get("password") or ""
        if len(password) < 8:
            raise ValidationError("Password must be at least 8 characters long.")
        if not re.search(r"[A-Za-z]", password):
            raise ValidationError("Password must include at least one letter.")
        if not re.search(r"\d", password):
            raise ValidationError("Password must include at least one number.")
        return password

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm = cleaned.get("confirm_password")
        if password and confirm and password != confirm:
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned

    def save(self):
        return User.objects.create_user(
            username=self.cleaned_data["username"],
            email=self.cleaned_data["email"],
            password=self.cleaned_data["password"],
        )


class LoginForm(forms.Form):
    """Login form that displays 'Incorrect username or password' on invalid credentials."""

    username = forms.CharField(
        required=True,
        error_messages={"required": "Please enter your username."},
        widget=forms.TextInput(attrs={
            "id": "id_login_username",
            "placeholder": "Enter your username",
            "autocomplete": "username",
        }),
    )
    password = forms.CharField(
        required=True,
        error_messages={"required": "Please enter your password."},
        widget=forms.PasswordInput(attrs={
            "id": "id_login_password",
            "placeholder": "Enter your password",
            "autocomplete": "current-password",
        }),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        username = (cleaned.get("username") or "").strip()
        password = cleaned.get("password") or ""

        if username and password:
            user = authenticate(self.request, username=username, password=password)
            if user is None:
                # Allow login by email as a nice convenience while keeping exact error string
                match = User.objects.filter(email__iexact=username).first()
                if match:
                    user = authenticate(self.request, username=match.username, password=password)
            if user is None:
                raise ValidationError("Incorrect username or password")
            self.user_cache = user
        return cleaned

    def get_user(self):
        return self.user_cache
