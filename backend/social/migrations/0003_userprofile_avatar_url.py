from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("social", "0002_profiles_notebooks_chats")]
    operations = [migrations.AddField(model_name="userprofile", name="avatar_url", field=models.URLField(blank=True, max_length=500))]
