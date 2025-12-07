from django.db import models


class Book(models.Model):
    title = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to='books/')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    embeddings_indexed_at = models.DateTimeField(null=True, blank=True)
    embeddings_indexing = models.BooleanField(default=False)

    def __str__(self):
        return self.title or f'Book {self.pk}'


class ChatMessage(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='messages')
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Message for {self.book} ({self.created_at.isoformat()})'
