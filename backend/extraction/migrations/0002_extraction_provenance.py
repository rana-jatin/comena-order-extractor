from django.db import migrations, models


class Migration(migrations.Migration):
    """Adds pipeline provenance: per-stage telemetry, audit warnings, the date
    relative dates were resolved against, and the server-derived edit set."""

    dependencies = [
        ("extraction", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="extractedorder",
            name="stage_metrics",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="extractedorder",
            name="warnings",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="extractedorder",
            name="reference_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="erppush",
            name="edited_fields",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
