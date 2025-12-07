#!/usr/bin/env python
"""Inspect raw PDF outline entries for book 9"""
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','reader.settings')
django.setup()

from PyPDF2 import PdfReader
p = 'media/books/ISLP_website.pdf'
reader = PdfReader(p)
print('Has outline:', hasattr(reader, 'outline'))
outline = reader.outline if hasattr(reader,'outline') else None
print('Outline type:', type(outline))

import pprint
pp = pprint.PrettyPrinter(depth=4)
if outline:
    print('Top-level outline length:', len(outline))
    # Print first 50 elements representation
    for i, item in enumerate(outline[:40],1):
        print('--- item', i, 'type', type(item))
        try:
            if isinstance(item, list):
                print(' list with len', len(item))
            else:
                print(' repr:', repr(item))
                try:
                    print(' title attr:', getattr(item,'title',None))
                except Exception:
                    pass
                try:
                    print(' dict keys:', list(item.keys()) if hasattr(item,'keys') else None)
                except Exception:
                    pass
        except Exception as e:
            print('err repr', e)
else:
    print('No outline')
