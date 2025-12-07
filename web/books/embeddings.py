import os
import re
import threading
import logging
from typing import List, Dict, Any

from django.conf import settings
from django.utils import timezone
from .pdf_utils import extract_outline_hierarchy, get_hierarchy_for_page, get_line_range_for_chunk

logger = logging.getLogger(__name__)

# Lazy-loaded placeholders
_MODEL = None
_CHROMA_CLIENT = None
_USE_FAKE_EMBED = False


def _get_model():
    global _MODEL
    if _MODEL is None:
        try:
            from sentence_transformers import SentenceTransformer
            _MODEL = SentenceTransformer('all-MiniLM-L6-v2')
        except Exception as e:
            # If sentence-transformers isn't available, fall back to a deterministic fake embedder
            global _USE_FAKE_EMBED
            _USE_FAKE_EMBED = True
            logger.warning('sentence-transformers not available, using fallback embeddings: %s', e)
            _MODEL = None
    return _MODEL


def _get_chroma_client():
    global _CHROMA_CLIENT
    if _CHROMA_CLIENT is None:
        try:
            import chromadb
        except Exception as e:
            logger.error('chromadb is not available: %s', e)
            raise
        persist_dir = getattr(settings, 'CHROMA_PERSIST_DIR', None)
        if not persist_dir:
            persist_dir = os.path.join(str(settings.BASE_DIR), 'chroma_db')
        os.makedirs(persist_dir, exist_ok=True)
        logger.debug('_get_chroma_client: using persist_directory=%s', persist_dir)
        # Use PersistentClient for proper persistence (chromadb >= 0.3.21)
        try:
            _CHROMA_CLIENT = chromadb.PersistentClient(path=persist_dir)
            logger.debug('_get_chroma_client: created PersistentClient')
        except Exception:
            # Fallback for older chromadb versions using Settings
            try:
                from chromadb.config import Settings
                cfg = Settings(persist_directory=persist_dir, is_persistent=True)
                _CHROMA_CLIENT = chromadb.Client(cfg)
                logger.debug('_get_chroma_client: created Client with Settings')
            except Exception as e:
                logger.error('_get_chroma_client: all client creation attempts failed: %s', e)
                # Last resort: in-memory client
                logger.warning('_get_chroma_client: falling back to in-memory Client')
                _CHROMA_CLIENT = chromadb.Client()
    return _CHROMA_CLIENT


def _fake_encode(texts, dim=384):
    # deterministic pseudo-random vectors from text
    import hashlib
    import struct
    vecs = []
    for t in texts:
        h = hashlib.sha256(t.encode('utf-8')).digest()
        # expand to required dim by hashing with index
        vals = []
        i = 0
        while len(vals) < dim:
            m = hashlib.sha256(h + struct.pack('>I', i)).digest()
            for j in range(0, len(m), 4):
                if len(vals) >= dim:
                    break
                chunk = m[j:j+4]
                # interpret as signed int32, scale to [-1,1]
                v = struct.unpack('>i', chunk)[0] / 2**31
                vals.append(float(v))
            i += 1
        vecs.append(vals)
    return vecs


def _encode_texts(texts):
    global _USE_FAKE_EMBED
    if _USE_FAKE_EMBED or _MODEL is None:
        return _fake_encode(texts)
    return _MODEL.encode(texts, show_progress_bar=False)


def _create_metadata(book_id: int, page_start: int, page_end: int, chunk: str, 
                     full_text: str, hierarchy: Dict[str, str]) -> Dict[str, Any]:
    """Create enhanced metadata for an embedding chunk.
    
    Args:
        book_id: The book ID
        page_start: Starting page number (1-based)
        page_end: Ending page number (1-based)
        chunk: The text chunk for this embedding
        full_text: The full page text (for line calculation)
        hierarchy: Dict with 'level_0', 'level_1', etc. keys from get_hierarchy_for_page()
        
    Returns:
        Metadata dict with book_id, page info, line info, and dynamic hierarchy levels
    """
    # Find the position of this chunk in the full text to get line numbers
    chunk_start = full_text.find(chunk)
    if chunk_start < 0:
        chunk_start = 0
    chunk_end = chunk_start + len(chunk)
    
    line_start, line_end = get_line_range_for_chunk(full_text, chunk_start, chunk_end)
    
    metadata = {
        'book_id': str(book_id),
        'page_start': page_start,
        'page_end': page_end,
        'line_start': line_start,
        'line_end': line_end,
    }
    
    # Add dynamic hierarchy levels if available (level_0, level_1, level_2, ...)
    if hierarchy:
        metadata.update(hierarchy)
    
    return metadata


def _chunk_text(text: str, max_chars: int = 1000) -> List[str]:
    if not text:
        return []
    text = text.strip()
    if len(text) <= max_chars:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + max_chars
        chunks.append(text[start:end])
        start = end
    return chunks


def index_book(book_id, book_file_path=None, batch_size=32):
    """Read PDF, create embeddings for page-level chunks, and store them in Chroma.

    Stored metadata: book_id, page_start/page_end, line_start/line_end, 
                     level_0, level_1, ... (dynamic hierarchy levels from PDF outline)
    """
    try:
        from PyPDF2 import PdfReader
    except Exception as e:
        logger.error('PyPDF2 is not available: %s', e)
        return

    from .models import Book

    try:
        book = Book.objects.get(pk=book_id)
    except Book.DoesNotExist:
        logger.exception('Book %s not found for indexing', book_id)
        return

    file_path = book_file_path or getattr(book.file, 'path', None)
    if not file_path or not os.path.exists(file_path):
        logger.error('Book file does not exist: %s', file_path)
        return

    # mark indexing started
    try:
        book.embeddings_indexing = True
        book.save(update_fields=['embeddings_indexing'])
    except Exception:
        pass

    try:
        reader = PdfReader(file_path)
        model = _get_model()
        client = _get_chroma_client()
        collection = client.get_or_create_collection(name='documents')
        logger.debug('index_book: opened PDF %s pages=%s', file_path, len(reader.pages))
        logger.debug('index_book: using chroma client %s, collection=%s', type(client), getattr(collection, 'name', '<unknown>'))
        print(f'index_book: opened PDF {file_path} pages={len(reader.pages)}')
        print(f'index_book: chroma client type={type(client)} collection={getattr(collection, "name", "<unknown>")}')

        # Extract outline hierarchy from PDF
        outline_tree, page_hierarchy_map = extract_outline_hierarchy(reader)
        logger.debug('index_book: extracted outline for %d pages', len(page_hierarchy_map))

        ids_batch = []
        docs_batch = []
        metadatas_batch = []
        texts_batch = []

        total = 0
        for page_idx, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ''
            except Exception:
                text = ''
            
            # Get hierarchy for this page
            hierarchy = get_hierarchy_for_page(page_idx, page_hierarchy_map)
            
            chunks = _chunk_text(text, max_chars=1200)
            if not chunks:
                chunks = ['']
            
            for ci, chunk in enumerate(chunks):
                doc_id = f"{book_id}_{page_idx}_{ci}"
                ids_batch.append(doc_id)
                docs_batch.append(chunk)
                
                # Create enhanced metadata
                metadata = _create_metadata(book_id, page_idx, page_idx, chunk, text, hierarchy)
                metadatas_batch.append(metadata)
                
                texts_batch.append(chunk)
                total += 1

                if len(ids_batch) >= batch_size:
                    logger.debug('index_book: upserting batch size=%s', len(ids_batch))
                    print(f'index_book: upserting batch size={len(ids_batch)}')
                    embeddings = _encode_texts(texts_batch)
                    collection.upsert(ids=ids_batch, metadatas=metadatas_batch, documents=docs_batch, embeddings=embeddings)
                    ids_batch = []
                    docs_batch = []
                    metadatas_batch = []
                    texts_batch = []

        if ids_batch:
            logger.debug('index_book: upserting final batch size=%s', len(ids_batch))
            print(f'index_book: upserting final batch size={len(ids_batch)}')
            embeddings = _encode_texts(texts_batch)
            collection.upsert(ids=ids_batch, metadatas=metadatas_batch, documents=docs_batch, embeddings=embeddings)

        # PersistentClient persists automatically; no explicit persist() call needed
        logger.debug('index_book: Chroma data persisted automatically')

        # mark indexed
        try:
            book.embeddings_indexed_at = timezone.now()
            book.embeddings_indexing = False
            book.save(update_fields=['embeddings_indexed_at', 'embeddings_indexing'])
        except Exception:
            pass

        logger.info('Indexed %d chunks for book %s', total, book_id)

    except Exception:
        logger.exception('Indexing failed for book %s', book_id)
        try:
            book.embeddings_indexing = False
            book.save(update_fields=['embeddings_indexing'])
        except Exception:
            pass


def enqueue_index_book(book_id):
    thread = threading.Thread(target=index_book, args=(book_id,), daemon=True)
    thread.start()


def query_page(book_id, page, query_text: str, top_k: int = 3):
    """Query the Chroma collection for the given book and page, returning up to `top_k` chunks.

    Returns a list of dicts: {'id': id, 'text': doc_text, 'metadata': metadata}
    """
    client = _get_chroma_client()
    collection = client.get_or_create_collection(name='documents')
    results = []
    logger.debug('query_page: book_id=%s page=%s query=%s top_k=%s', book_id, page, (query_text[:200] + '...') if query_text else '', top_k)
    # First try a scoped query (book+page)
    try:
        # chromadb expects a single operator in `where` for some versions; use $and to be compatible
        # Indexing stores per-chunk metadata as 'page_start' and 'page_end' (page ranges).
        # Use 'page_start' equality because chunks are indexed per page (start==end==page).
        where_filter = {"$and": [{"book_id": str(book_id)}, {"page_start": int(page)}]}
        try:
            resp = collection.query(query_texts=[query_text], n_results=top_k, where=where_filter)
        except TypeError:
            # older clients may expect lists as values
            where_filter_alt = {"$and": [{"book_id": [str(book_id)]}, {"page_start": [int(page)]}]}
            resp = collection.query(query_texts=[query_text], n_results=top_k, where=where_filter_alt)

        docs = None
        metadatas = None
        ids = None
        if isinstance(resp, dict):
            docs = resp.get('documents')
            metadatas = resp.get('metadatas')
            ids = resp.get('ids')
        else:
            docs = getattr(resp, 'documents', None)
            metadatas = getattr(resp, 'metadatas', None)
            ids = getattr(resp, 'ids', None)

        if docs:
            first_docs = docs[0] if isinstance(docs[0], list) else docs
            first_metas = (metadatas[0] if isinstance(metadatas and metadatas[0], list) else metadatas) if metadatas else [None] * len(first_docs)
            first_ids = (ids[0] if isinstance(ids and ids[0], list) else ids) if ids else [None] * len(first_docs)
            logger.debug('query_page: query() returned %s docs, %s metadatas', len(first_docs), len(first_metas) if first_metas else 0)
            for i, d in enumerate(first_docs[:top_k]):
                results.append({'id': (first_ids[i] if first_ids and i < len(first_ids) else None), 'text': d, 'metadata': (first_metas[i] if first_metas and i < len(first_metas) else None)})
            return results
    except Exception:
        logger.exception('query_page: collection.query() failed, falling back to collection.get()')

    # Fallback: retrieve all items and filter by metadata
    try:
        # request available fields; some chroma versions don't support 'ids' in include
        all_data = collection.get(include=['documents', 'metadatas'])
        docs = all_data.get('documents') or []
        metadatas = all_data.get('metadatas') or []
        ids = all_data.get('ids') or [] if isinstance(all_data, dict) else []
        if docs and isinstance(docs[0], list):
            docs = docs[0]
        if metadatas and isinstance(metadatas[0], list):
            metadatas = metadatas[0]
        if ids and isinstance(ids[0], list):
            ids = ids[0]

        logger.debug('query_page: collection.get() returned %s items', len(metadatas))
        for i, meta in enumerate(metadatas):
            try:
                if not meta:
                    continue
                # Support metadata that stores page as 'page_start'/'page_end' or legacy 'page'
                b = str(meta.get('book_id'))
                pstart = meta.get('page_start') if meta.get('page_start') is not None else meta.get('page')
                pend = meta.get('page_end') if meta.get('page_end') is not None else meta.get('page')
                if b == str(book_id) and pstart is not None:
                    try:
                        pstart_i = int(pstart)
                    except Exception:
                        pstart_i = None
                    try:
                        pend_i = int(pend) if pend is not None else pstart_i
                    except Exception:
                        pend_i = pstart_i

                    if pstart_i is not None and pstart_i <= int(page) <= (pend_i if pend_i is not None else pstart_i):
                        results.append({'id': (ids[i] if ids and i < len(ids) else None), 'text': docs[i], 'metadata': meta})
                        if len(results) >= top_k:
                            break
            except Exception:
                continue
    except Exception:
        logger.exception('query_page: collection.get() failed')
        return []

    # If still empty, try a broader book-scoped query (no page restriction)
    if not results:
        try:
            logger.debug('query_page: no results for page=%s; trying broader book-scoped query', page)
            try:
                resp2 = collection.query(query_texts=[query_text], n_results=top_k, where={"book_id": str(book_id)})
            except TypeError:
                resp2 = collection.query(query_texts=[query_text], n_results=top_k, where={"book_id": [str(book_id)]})

            docs2 = None
            metadatas2 = None
            ids2 = None
            if isinstance(resp2, dict):
                docs2 = resp2.get('documents')
                metadatas2 = resp2.get('metadatas')
                ids2 = resp2.get('ids')
            else:
                docs2 = getattr(resp2, 'documents', None)
                metadatas2 = getattr(resp2, 'metadatas', None)
                ids2 = getattr(resp2, 'ids', None)

            if docs2:
                first_docs = docs2[0] if isinstance(docs2[0], list) else docs2
                first_metas = (metadatas2[0] if isinstance(metadatas2 and metadatas2[0], list) else metadatas2) if metadatas2 else [None] * len(first_docs)
                first_ids = (ids2[0] if isinstance(ids2 and ids2[0], list) else ids2) if ids2 else [None] * len(first_docs)
                for i, d in enumerate(first_docs[:top_k]):
                    results.append({'id': (first_ids[i] if first_ids and i < len(first_ids) else None), 'text': d, 'metadata': (first_metas[i] if first_metas and i < len(first_metas) else None)})
        except Exception:
            logger.exception('query_page: broader book-scoped query failed')

    logger.debug('query_page: returning %s result(s)', len(results))
    return results
