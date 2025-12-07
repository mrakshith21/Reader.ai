```python
#!/usr/bin/env python
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','reader.settings')
django.setup()
from PyPDF2 import PdfReader
from books.pdf_utils import extract_outline_hierarchy, get_hierarchy_for_page
reader = PdfReader('media/books/ISLP_website.pdf')
outline_tree, page_map = extract_outline_hierarchy(reader)
print('pages in map:', sorted(list(page_map.keys()))[:20])
for p in [34, 406, 409, 419, 432]:
    h = get_hierarchy_for_page(p, page_map)
    print(f'page {p} ->', h)
print('max pages in map:', max(page_map.keys()) if page_map else None)

```
