from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("shop", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="order",
            name="slug",
            field=models.CharField(max_length=64, null=True, blank=True),
        ),
        AddIndexConcurrently(
            model_name="order",
            index=models.Index(fields=["slug"], name="order_slug_idx"),
        ),
    ]
