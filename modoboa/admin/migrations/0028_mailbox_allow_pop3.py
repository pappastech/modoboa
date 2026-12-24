from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("admin", "0027_dkim_key_selector_validator"),
    ]

    operations = [
        migrations.AddField(
            model_name="mailbox",
            name="allow_pop3",
            field=models.BooleanField(default=False),
        ),
    ]
