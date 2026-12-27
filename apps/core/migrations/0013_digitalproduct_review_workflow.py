from django.db import migrations, models


def mark_existing_public_products_approved(apps, schema_editor):
    DigitalProduct = apps.get_model("core", "DigitalProduct")
    DigitalProduct.objects.filter(is_published=True).update(review_status="approved")


class Migration(migrations.Migration):
    dependencies = [("core", "0012_course_is_new_digitalproduct_is_new")]

    operations = [
        migrations.AddField(
            model_name="digitalproduct",
            name="access_conditions",
            field=models.TextField(blank=True, help_text="Précisez comment l'acheteur ou le lecteur accède au contenu."),
        ),
        migrations.AddField(
            model_name="digitalproduct",
            name="review_status",
            field=models.CharField(choices=[("draft", "Brouillon"), ("pending", "En attente de validation"), ("approved", "Validé"), ("rejected", "À corriger")], default="draft", max_length=16),
        ),
        migrations.AddField(
            model_name="digitalproduct",
            name="submitted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(mark_existing_public_products_approved, migrations.RunPython.noop),
    ]
