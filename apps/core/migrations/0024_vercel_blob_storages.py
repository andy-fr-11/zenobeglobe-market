import apps.core.storage
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0023_commissionrule_sellerpayoutrequest_creatorearning_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="digitalproduct",
            name="cover_image",
            field=models.FileField(
                blank=True,
                storage=apps.core.storage.PublicVercelBlobStorage(),
                upload_to="marketplace_covers/%Y/%m/",
            ),
        ),
        migrations.AlterField(
            model_name="digitalproduct",
            name="file",
            field=models.FileField(
                blank=True,
                storage=apps.core.storage.PrivateVercelBlobStorage(),
                upload_to="marketplace_products/%Y/%m/",
            ),
        ),
        migrations.AlterField(
            model_name="lessonresource",
            name="file",
            field=models.FileField(
                blank=True,
                storage=apps.core.storage.PrivateVercelBlobStorage(),
                upload_to="course_resources/%Y/%m/",
            ),
        ),
    ]
