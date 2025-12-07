import json
import logging
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from .models import Book, ChatMessage
from .forms import BookUploadForm
from . import embeddings
from .chat_service import ChatService
import os
from django.views.decorators.http import require_http_methods
from django.shortcuts import HttpResponseRedirect

logger = logging.getLogger(__name__)


def book_list(request):
    if request.method == 'POST':
        form = BookUploadForm(request.POST, request.FILES)
        if form.is_valid():
            # populate title from uploaded filename if not provided
            book = form.save(commit=False)
            uploaded = request.FILES.get('file')
            if uploaded and not book.title:
                name = os.path.splitext(uploaded.name)[0]
                book.title = name
            book.save()
            try:
                embeddings.enqueue_index_book(book.pk)
            except Exception:
                # don't fail the upload if embedding indexing has problems
                pass
            return redirect('books:detail', pk=book.pk)
    else:
        form = BookUploadForm()
    books = Book.objects.order_by('-uploaded_at')
    return render(request, 'books/list.html', {'books': books, 'form': form})


def book_detail(request, pk):
    book = get_object_or_404(Book, pk=pk)
    return render(request, 'books/detail.html', {'book': book})


@require_POST
def book_delete(request, pk):
    book = get_object_or_404(Book, pk=pk)
    # remove file from storage if present
    try:
        book.file.delete(save=False)
    except Exception:
        pass
    book.delete()
    return redirect('books:list')


def messages_api(request, pk):
    book = get_object_or_404(Book, pk=pk)
    qs = book.messages.order_by('created_at')
    data = [{'id': m.id, 'text': m.text, 'created_at': m.created_at.isoformat()} for m in qs]
    return JsonResponse({'messages': data})


@require_POST
def post_message_api(request, pk):
    book = get_object_or_404(Book, pk=pk)
    try:
        payload = json.loads(request.body.decode() or '{}')
    except Exception:
        return HttpResponseBadRequest('invalid json')
    text = payload.get('text')
    if not text:
        return HttpResponseBadRequest('text required')
    msg = ChatMessage.objects.create(book=book, text=text)
    return JsonResponse({'id': msg.id, 'text': msg.text, 'created_at': msg.created_at.isoformat()})


@require_POST
def chat_answer(request, pk):
    """Handle a chat request for a given book page. Performs a RAG search restricted to the provided page,
    calls Gemini (if available) with the retrieved contexts and conversation history, stores history, and
    returns the assistant answer and the top-3 source snippets.
    """
    book = get_object_or_404(Book, pk=pk)
    try:
        payload = json.loads(request.body.decode() or '{}')
    except Exception:
        return HttpResponseBadRequest('invalid json')
    text = payload.get('text')
    page = payload.get('page')
    if not text or page is None:
        return HttpResponseBadRequest('text and page required')

    # Use the chat service to process the request
    chat_service = ChatService(book, request)
    result = chat_service.process_chat_request(text, page)
    
    return JsonResponse(result)
