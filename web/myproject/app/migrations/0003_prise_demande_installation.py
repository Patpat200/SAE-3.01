from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("app", "0002_prise_identifiant_mqtt")]
    operations = [
        migrations.AddField(
            model_name="prise",
            name="demande_installation",
            field=models.UUIDField(editable=False, null=True, unique=True),
        ),
    ]
