import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "auracast.settings")
application = get_wsgi_application()

# A Vercel function gets a writable but ephemeral /tmp directory. Initialize
# its SQLite schema when the function instance starts.
if os.environ.get("VERCEL") == "1":
    from django.core.management import call_command

    call_command("migrate", interactive=False, verbosity=0)
