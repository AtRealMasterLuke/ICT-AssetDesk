from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from django.utils import timezone

from core.models import SiteSettings
from tickets.services import clear_old_reporters


@receiver(user_logged_in)
def clear_reporters_daily(sender, **kwargs):
    """Vercel has no background worker, so the first sign-in each day does the clean-up."""
    if SiteSettings.load().reporters_last_cleared_on != timezone.localdate():
        clear_old_reporters()
