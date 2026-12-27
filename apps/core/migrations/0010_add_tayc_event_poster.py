from django.db import migrations


POSTER_URL = "https://media.tikerama.com/events/cover/55691945-9e25-4829-9058-286e47589114/conversions/tayc-homecoming-18-decembre-6ad3ad6d60650-thumbnail.jpg"
EVENT_SLUG = "tayc-homecoming-18-decembre-2026"


def attach_poster(apps, schema_editor):
    Event = apps.get_model("core", "Event")
    Event.objects.filter(slug=EVENT_SLUG).update(image_url=POSTER_URL)


def remove_poster(apps, schema_editor):
    Event = apps.get_model("core", "Event")
    Event.objects.filter(slug=EVENT_SLUG, image_url=POSTER_URL).update(image_url="")


class Migration(migrations.Migration):
    dependencies = [("core", "0009_event_sellerapplication_digitalproduct_views_count")]

    operations = [migrations.RunPython(attach_poster, remove_poster)]
