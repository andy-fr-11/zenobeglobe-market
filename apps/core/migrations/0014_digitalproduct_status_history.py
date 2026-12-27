from django.db import migrations, models
from django.utils import timezone
import django.db.models.deletion


def migrate_statuses_and_seed_history(apps, schema_editor):
    Product = apps.get_model("core", "DigitalProduct")
    History = apps.get_model("core", "DigitalProductStatusHistory")
    now = timezone.now()
    for product in Product.objects.all().iterator():
        old_status = product.review_status
        if product.is_published:
            new_status = "published"
        elif old_status == "pending":
            new_status = "submitted"
        elif old_status in {"draft", "approved", "rejected"}:
            new_status = old_status
        else:
            new_status = "draft"
        Product.objects.filter(pk=product.pk).update(review_status=new_status)
        History.objects.create(
            product_id=product.pk,
            status=new_status,
            note="État initial enregistré lors de l'activation de l'historique.",
            created_at=now,
        )


class Migration(migrations.Migration):
    dependencies = [("core", "0013_digitalproduct_review_workflow")]

    operations = [
        migrations.AlterField(
            model_name="digitalproduct",
            name="review_status",
            field=models.CharField(
                choices=[
                    ("draft", "Brouillon"),
                    ("submitted", "Soumis"),
                    ("under_review", "En vérification"),
                    ("approved", "Approuvé"),
                    ("published", "Publié"),
                    ("rejected", "Rejeté"),
                    ("suspended", "Suspendu"),
                    ("archived", "Archivé"),
                ],
                default="draft",
                max_length=16,
            ),
        ),
        migrations.CreateModel(
            name="DigitalProductStatusHistory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("draft", "Brouillon"), ("submitted", "Soumis"), ("under_review", "En vérification"), ("approved", "Approuvé"), ("published", "Publié"), ("rejected", "Rejeté"), ("suspended", "Suspendu"), ("archived", "Archivé")], max_length=16)),
                ("note", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("changed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="product_status_changes", to="accounts.user")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="status_history", to="core.digitalproduct")),
            ],
            options={"ordering": ("-created_at", "-id")},
        ),
        migrations.RunPython(migrate_statuses_and_seed_history, migrations.RunPython.noop),
    ]
