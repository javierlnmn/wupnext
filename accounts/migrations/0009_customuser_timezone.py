from django.db import migrations, models

import accounts.models


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0008_delete_user_preferences'),
    ]

    operations = [
        migrations.AddField(
            model_name='customuser',
            name='timezone',
            field=models.CharField(
                choices=accounts.models.get_timezone_choices,
                default='UTC',
                max_length=64,
            ),
        ),
    ]
