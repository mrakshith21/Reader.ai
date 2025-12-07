#!/usr/bin/env python
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','reader.settings')
django.setup()
from PyPDF2 import PdfReader
from books.pdf_utils import _resolve_outline_page
r = PdfReader('media/books/ISLP_website.pdf')
print('outline length', len(r.outline))
for i,item in enumerate(r.outline[:40],1):
    print('\n---', i, type(item))
    try:
        title = getattr(item,'title', None)
    except Exception:
        title = None
    print('title attr:', title)
    try:
        page_v = None
        if hasattr(item,'page'):
            page_v = item.page
        else:
            page_v = item.get('/Page') if hasattr(item,'get') else None
        print('raw page value:', page_v)
    except Exception as e:
        print('raw page err', e)
    try:
        resolved = _resolve_outline_page(r, item)
        print('resolved page:', resolved)
    except Exception as e:
        print('resolve err', e)
