```python
from PyPDF2 import PdfReader
r=PdfReader('media/books/ISLP_website.pdf')
print([a for a in dir(r) if 'page' in a.lower() or 'outline' in a.lower() or 'get_' in a.lower()][:200])
print('has get_page_number?', hasattr(r,'get_page_number'))
print('has get_destination_page_number?', hasattr(r,'get_destination_page_number'))
print('has get_page_index?', hasattr(r,'get_page_index'))
print('len pages', len(r.pages))

```
