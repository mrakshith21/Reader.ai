```python
import os
import django

# Ensure Django settings are configured so embeddings._get_chroma_client can read settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'reader.settings')
try:
    django.setup()
except Exception:
    # If django is already configured or setup fails, continue; embeddings may still work
    pass

from books import embeddings

res = embeddings.query_page(9, 406, "", top_k=5)
print('results:', len(res))
for r in res:
    print('ID:', r.get('id'))
    meta = r.get('metadata') or {}
    print('meta keys:', list(meta.keys()))
    print('page_start:', meta.get('page_start'), 'page_end:', meta.get('page_end'))
    print('line_start:', meta.get('line_start'), 'line_end:', meta.get('line_end'))
    print('text snippet:', (r.get('text') or '')[:160].replace('\n',' '))
    print('---')

```
