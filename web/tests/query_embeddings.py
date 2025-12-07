#!/usr/bin/env python
"""Show embeddings for 'deep learning' with full metadata including hierarchy"""

import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'reader.settings')
django.setup()

from books import embeddings

book_id = 9
query = 'deep learning'

print(f'\n=== Embeddings for Book {book_id}: "{query}" ===\n')

client = embeddings._get_chroma_client()
collection = client.get_or_create_collection(name='documents')

try:
    results = collection.query(
        query_texts=[query],
        n_results=5,
        where={"book_id": str(book_id)}
    )
    
    if results and results.get('documents'):
        print(f'Found {len(results["documents"][0])} results:\n')
        for i, (doc, meta, doc_id) in enumerate(zip(results['documents'][0], results['metadatas'][0], results['ids'][0]), 1):
            print(f'{"="*70}')
            print(f'Result {i}')
            print(f'{"="*70}')
            print(f'ID: {doc_id}')
            print(f'\nText:')
            print(f'{doc[:300]}...' if len(doc) > 300 else f'{doc}')
            print(f'\nLocation:')
            print(f'  Pages: {meta.get("page_start")}-{meta.get("page_end")}')
            print(f'  Lines: {meta.get("line_start")}-{meta.get("line_end")}')
            
            # Print hierarchy
            level_keys = sorted([k for k in meta.keys() if k.startswith('level_')])
            if level_keys:
                print(f'\nHierarchy:')
                for key in level_keys:
                    print(f'  {key}: {meta.get(key)}')
            else:
                print(f'\nHierarchy: (not available)')
            print()
    else:
        print('No results found.')
except Exception as e:
    print(f'Error: {e}')
    import traceback
    traceback.print_exc()
