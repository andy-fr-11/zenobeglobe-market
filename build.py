import os

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.production"

import django
from django.core.management import call_command

django.setup()
call_command("migrate", interactive=False)
