from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_passwordresetotp"),
    ]

    operations = [
        migrations.AddField(
            model_name="adminprofile",
            name="profile_image",
            field=models.ImageField(blank=True, null=True, upload_to="admin_profiles/"),
        ),
    ]
