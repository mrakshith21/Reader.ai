from django import forms
from .models import Book


class BookUploadForm(forms.ModelForm):
    class Meta:
        model = Book
        # title is populated automatically from the uploaded file name
        fields = ['file']
