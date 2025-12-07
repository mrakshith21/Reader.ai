#!/usr/bin/env python
"""Re-index book 9 and show 'deep learning' hits with hierarchy info"""
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','reader.settings')
django.setup()

from books import embeddings
from books.models import Book

book_id = 9
print('\nRe-indexing book', book_id)
embeddings.index_book(book_id)
print('\nIndexing done. Querying Chroma now...')

client = embeddings._get_chroma_client()
collection = client.get_or_create_collection(name='documents')
query = 'deep learning'
results = collection.query(query_texts=[query], n_results=10, where={"book_id": str(book_id)})
if results and results.get('documents'):
    for i, (doc, meta, doc_id) in enumerate(zip(results['documents'][0], results['metadatas'][0], results['ids'][0]), 1):
        print('\n---- Result', i, '----')
        print('ID:', doc_id)
        print('Pages:', meta.get('page_start'), '-', meta.get('page_end'))
        print('Lines:', meta.get('line_start'), '-', meta.get('line_end'))
        level_keys = sorted([k for k in meta.keys() if k.startswith('level_')])
        if level_keys:
            print('Hierarchy:')
            for k in level_keys:
                print(' ', k, ':', meta.get(k))
        else:
            print('Hierarchy: (none)')
        print('Text snippet:', (doc[:250] + '...') if len(doc) > 250 else doc)
else:
    print('No results found for query')
