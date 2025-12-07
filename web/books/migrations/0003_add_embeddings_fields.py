from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('books', '0002_remove_chatmessage_page'),
    ]

    operations = [
        migrations.AddField(
            model_name='book',
            name='embeddings_indexed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='book',
            name='embeddings_indexing',
            field=models.BooleanField(default=False),
        ),
    ]
