import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [
        ('garage', '0003_servicerecord_estimated_cost_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField(
            model_name='userprofile', name='role',
            field=models.CharField(choices=[('admin', 'Admin'), ('garage', 'Garage staff'), ('owner', 'Vehicle owner')], default='garage', max_length=12),
        ),
        migrations.AddField(
            model_name='vehicle', name='owner',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='owned_vehicles', to=settings.AUTH_USER_MODEL),
        ),
        migrations.CreateModel(
            name='PartReplacement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('part_name', models.CharField(max_length=120)),
                ('replacement_date', models.DateField()),
                ('next_replacement_date', models.DateField(blank=True, null=True)),
                ('mileage_km', models.PositiveIntegerField(blank=True, null=True)),
                ('cost', models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ('warranty_until', models.DateField(blank=True, null=True)),
                ('notes', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('garage', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='part_replacements', to='garage.garage')),
                ('vehicle', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='part_replacements', to='garage.vehicle')),
            ],
            options={'ordering': ['-replacement_date', '-created_at']},
        ),
    ]
