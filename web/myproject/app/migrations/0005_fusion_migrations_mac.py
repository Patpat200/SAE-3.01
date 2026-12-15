"""Réunit la migration MAC faite sur le Raspberry Pi et celle du dépôt."""

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0004_identifiant_mqtt_mac"),
        ("app", "0004_prise_mac_detection"),
    ]

    operations = [
        # Définition finale du champ, quel que soit l'ordre d'application des deux 0004.
        migrations.AlterField(
            model_name="prise",
            name="identifiant_mqtt",
            field=models.CharField(
                blank=True,
                help_text="Adresse MAC de la prise (12 caractères hexadécimaux), utilisée dans ses topics MQTT.",
                max_length=12,
                null=True,
                unique=True,
                validators=[django.core.validators.RegexValidator("\\A[0-9A-F]{12}\\Z")],
                verbose_name="adresse MAC",
            ),
        ),
    ]
