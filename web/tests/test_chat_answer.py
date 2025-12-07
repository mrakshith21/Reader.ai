```python
import os
import sys
sys.path.insert(0, '.')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'reader.settings')
import django
django.setup()

from books import embeddings
import logging

logging.basicConfig(level=logging.DEBUG, format='%(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

print("=== CHAT ANSWER DIAGNOSTIC TEST ===\n")

# Test 1: Check embeddings and RAG
print("1. Testing RAG (Retrieval-Augmented Generation):")
try:
    client = embeddings._get_chroma_client()
    collection = client.get_or_create_collection(name='documents')
    
    # Add test data
    test_docs = [
        'The quick brown fox jumps over the lazy dog',
        'Python is a powerful programming language',
        'Django is a web framework for building applications'
    ]
    
    embeddings_list = embeddings._encode_texts(test_docs)
    collection.upsert(
        ids=['test1', 'test2', 'test3'],
        documents=test_docs,
        metadatas=[
            {'book_id': '1', 'page': 1},
            {'book_id': '1', 'page': 2},
            {'book_id': '1', 'page': 3}
        ],
        embeddings=embeddings_list
    )
    print("   ✓ Test data inserted successfully")
    
    # Test query
    results = embeddings.query_page(1, 1, 'fox jumps', top_k=1)
    print(f"   ✓ Query returned {len(results)} result(s)")
    if results:
        print(f"     Result: {results[0]['text'][:50]}...")
except Exception as e:
    print(f"   ✗ RAG test failed: {e}")
    import traceback
    traceback.print_exc()

# Test 2: Check Google GenAI availability
print("\n2. Testing Google GenAI availability:")
tried_modules = []
genai = None
for mod_name in ('google.generativeai', 'google.genai', 'genai'):
    try:
        tried_modules.append(mod_name)
        genai = __import__(mod_name, fromlist=['*'])
        print(f"   ✓ Successfully imported: {mod_name}")
        break
    except Exception as e:
        print(f"   ✗ Failed to import {mod_name}: {type(e).__name__}")

if genai is None:
    print(f"   ⚠ No genai module found. Tried: {tried_modules}")
    print("   → Install with: pip install google-generativeai")
else:
    # Check API key
    api_key = os.environ.get('GOOGLE_API_KEY') or os.environ.get('GENAI_API_KEY')
    if api_key:
        print(f"   ✓ API key found (length: {len(api_key)} chars)")
    else:
        print("   ✗ No API key configured in environment variables")
        print("   → Set GOOGLE_API_KEY or GENAI_API_KEY environment variable")
    
    # Test genai methods
    if hasattr(genai, 'generate_text'):
        print("   ✓ genai.generate_text method available")
    else:
        print("   ✗ genai.generate_text not available")
    
    if hasattr(genai, 'generate'):
        print("   ✓ genai.generate method available")
    else:
        print("   ✗ genai.generate not available")
    
    if hasattr(genai, 'GenerativeModel'):
        print("   ✓ genai.GenerativeModel available")
    else:
        print("   ✗ genai.GenerativeModel not available")

# Test 3: Simulate chat_answer request
print("\n3. Simulating chat_answer request logic:")
try:
    from django.test import RequestFactory
    from books.models import Book
    from books.views import chat_answer
    
    # Create a test book if needed
    book, created = Book.objects.get_or_create(
        pk=1,
        defaults={'title': 'Test Book'}
    )
    print(f"   {'✓ Created' if created else '✓ Using existing'} test book: {book.title}")
    
    # Create a mock request
    factory = RequestFactory()
    import json
    payload = json.dumps({'text': 'What is the quick brown fox?', 'page': 1})
    
    request = factory.post(
        f'/books/{book.pk}/chat/answer/',
        data=payload,
        content_type='application/json'
    )
    request.session = {}
    
    print("   ✓ Mock request created successfully")
    print("   ✓ Calling chat_answer view...")
    
    response = chat_answer(request, book.pk)
    response_data = json.loads(response.content)
    
    print(f"   ✓ Response received")
    print(f"     Answer: {response_data.get('answer', 'N/A')[:100]}...")
    print(f"     Sources: {len(response_data.get('sources', []))} items")
    print(f"     LLM Error: {response_data.get('debug', {}).get('llm_error', 'None')}")
    
except Exception as e:
    print(f"   ✗ Simulation failed: {e}")
    import traceback
    traceback.print_exc()

print("\n=== END DIAGNOSTIC TEST ===")

```
