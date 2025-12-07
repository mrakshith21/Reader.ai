```python
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'reader.settings')
try:
    django.setup()
except Exception:
    pass

from books.chat_service import ChatService

class DummyReq:
    def __init__(self):
        self.session = {}

svc = ChatService(book=None, request=DummyReq())

sample_contexts = [
    {'id': '9_28_0', 'metadata': {'book_id': '9','page_start':28,'page_end':28,'line_start':5,'line_end':7,'level_0':'2 Statistical Learning','level_1':'2.1 What Is Statistical Learning?','level_2':'2.1.1 Why Estimate f? '}, 'text':'Why estimate f? Because...'},
    {'id': '9_28_1', 'metadata': {'book_id': '9','page_start':28,'page_end':28,'line_start':1,'line_end':3,'level_0':'2 Statistical Learning','level_1':'2.1 What Is Statistical Learning?','level_2':'2.1.1 Why Estimate f? '}, 'text':'Intro...'}
]

prompt = svc.build_prompt(sample_contexts, history=[{'role':'user','text':'Which chapter am I reading?'}], query='Which chapter am I reading?')
print('\n----- PROMPT START -----\n')
print(prompt)
print('\n----- PROMPT END -----\n')

sources = svc.get_sources(sample_contexts)
print('Sources returned to UI:')
for s in sources:
    print(s['citation'])
    print(s['metadata'])
    print('-----')

```
