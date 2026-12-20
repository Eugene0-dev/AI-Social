from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("social", "0003_userprofile_avatar_url"),
    ]

    operations = [
        migrations.CreateModel(
            name="GitHubImportedMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("external_id", models.CharField(max_length=180, unique=True)),
                ("source_path", models.CharField(max_length=255)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("message", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="github_import", to="social.message")),
            ],
        ),
    ]
