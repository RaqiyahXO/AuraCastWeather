"""Signals for AuraCast, including Google sign-in email notifications."""
import logging

from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.core.mail import send_mail
from django.dispatch import receiver
from django.utils import timezone

logger = logging.getLogger(__name__)


def send_google_login_notification(user, request=None) -> bool:
    """Send a sign-in notification email to the user's Google account."""
    if not user or not user.email:
        return False

    timestamp = timezone.now().strftime("%Y-%m-%d %H:%M UTC")
    subject = "New Google Sign-In to Your AuraCast Account"
    message = (
        f"Hello {user.get_short_name() or user.username},\n\n"
        f"Your Google account was just used to sign in to AuraCast at {timestamp}.\n\n"
        "If this was you, no further action is needed. Enjoy planning your day with "
        "live weather forecasts, activity scores, and global alerts.\n\n"
        "If you did not authorize this sign-in, please secure your Google account "
        "immediately and contact support.\n\n"
        "— The AuraCast Team"
    )
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
        logger.info("Sent Google login notification to %s", user.email)
        return True
    except Exception as exc:
        logger.warning("Failed to send Google login notification to %s: %s", user.email, exc)
        return False


@receiver(user_logged_in)
def handle_user_logged_in(sender, request, user, **kwargs):
    """Trigger email alert when the user signs in via Google OAuth (django-allauth)."""
    if not getattr(settings, "HAS_ALLAUTH", False):
        return
    try:
        from allauth.socialaccount.models import SocialAccount
        if SocialAccount.objects.filter(user=user, provider="google").exists():
            # Only send if logged in via social auth backend or recent login
            backend = request.session.get("_auth_user_backend", "") if request else ""
            if "allauth" in backend:
                send_google_login_notification(user, request)
    except Exception as exc:
        logger.debug("Skipped Google login notification check: %s", exc)
