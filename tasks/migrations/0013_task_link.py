from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('tasks', '0012_update_archive_tasks_from_parent'),
    ]

    operations = [
        migrations.AddField(
            model_name='task',
            name='link',
            field=models.URLField(blank=True, max_length=2048),
        ),
    ]
