import logging
import os
import json
from typing import Optional, List, Dict, Any
from django.http import HttpRequest

from .models import Book, ChatMessage
from . import embeddings

logger = logging.getLogger(__name__)


class ChatService:
    """Service for handling chat operations including RAG, LLM calls, and conversation history."""

    def __init__(self, book: Book, request: HttpRequest):
        """Initialize the chat service for a specific book and request.
        
        Args:
            book: The Book instance to provide chat for
            request: The Django request object (used for session management)
        """
        self.book = book
        self.request = request
        self.logger = logger

    def get_conversation_history(self, page: int) -> List[Dict[str, str]]:
        """Retrieve conversation history from session, scoped to book+page.
        
        Args:
            page: The page number to scope the history to
            
        Returns:
            List of message dicts with 'role' and 'text' keys
        """
        sess_key = f'chat_history_{self.book.pk}_{page}'
        return self.request.session.get(sess_key, [])

    def save_conversation_history(self, page: int, history: List[Dict[str, str]]) -> None:
        """Save conversation history to session.
        
        Args:
            page: The page number to scope the history to
            history: The conversation history to save
        """
        sess_key = f'chat_history_{self.book.pk}_{page}'
        self.request.session[sess_key] = history
        self.request.session.modified = True

    def retrieve_context(self, page: int, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Retrieve relevant context chunks for the query using RAG.
        
        Args:
            page: The page number to restrict search to
            query: The user's query text
            top_k: Number of top results to return
            
        Returns:
            List of context dicts with 'text', 'metadata', and 'id' keys
        """
        self.logger.debug(
            'retrieve_context: book=%s page=%s query=%s top_k=%s',
            self.book.pk, page, (query[:200] + '...') if query else '', top_k
        )
        try:
            contexts = embeddings.query_page(self.book.pk, int(page), query, top_k=top_k)
            self.logger.debug('retrieve_context: retrieved %s context(s)', len(contexts))
            for i, c in enumerate(contexts):
                self.logger.debug(
                    'retrieve_context: context %s meta=%s text_snippet=%s',
                    i, c.get('metadata'), (c.get('text', '')[:200] + '...')
                )
            return contexts
        except Exception:
            self.logger.exception('retrieve_context: embeddings.query_page failed')
            return []

    def build_prompt(self, contexts: List[Dict[str, Any]], history: List[Dict[str, str]], query: str) -> str:
        """Build the prompt to send to the LLM.
        
        Args:
            contexts: List of context chunks retrieved from RAG
            history: Conversation history
            query: The current user query
            
        Returns:
            The formatted prompt string
        """
        # For each context include its metadata (sanitized) and text so the LLM
        # has access to structured provenance (page, line ranges, and hierarchy).
        # IMPORTANT: do NOT expose internal chunk IDs or storage identifiers to the user.
        # We remove internal fields like 'book_id' from the serialized metadata before
        # embedding it in the prompt. Add an explicit instruction forbidding the model
        # from disclosing internal IDs; require human-friendly citation formats.
        snippet_blocks = []
        for c in contexts:
            # Do not include the raw chunk id in the prompt (this caused the model
            # to output e.g. "Source 9_28_0"). Instead include only useful provenance.
            meta = c.get('metadata') or {}
            # Filter out storage/internal-only keys
            meta_filtered = {k: v for k, v in meta.items() if k not in ('book_id',)}
            text = c.get('text', '')
            meta_json = json.dumps(meta_filtered, ensure_ascii=False)
            block = f"Metadata: {meta_json}\nText:\n{text}"
            snippet_blocks.append(block)

        snippets_text = "\n\n---\n\n".join(snippet_blocks)

        prompt_parts = [
            "You are a helpful assistant that answers questions using ONLY the provided page snippets and their metadata.",
            "Do NOT reveal or print any internal identifiers, chunk IDs, collection IDs, or raw metadata keys such as 'book_id' or storage IDs (for example: 'Source 9_28_0').",
            "When citing sources to the user, use only human-friendly citations that include chapter/section titles and page/line ranges. For example: '(Chapter: 10 Deep Learning — Section: 10.2 Multilayer Neural Networks; pp. 406-406; lines 20-34)'.",
            "Provided page snippets (top results):",
            snippets_text,
            "Conversation history:",
        ]
        # include last few turns for context
        for turn in history[-6:]:
            prompt_parts.append(f"{turn.get('role')}: {turn.get('text')}")
        prompt_parts.append(f"user: {query}")
        return "\n\n".join(prompt_parts)

    def call_llm(self, prompt: str) -> tuple[Optional[str], Optional[str]]:
        """Call the LLM (Gemini) with the prompt.
        
        Args:
            prompt: The formatted prompt to send to the LLM
            
        Returns:
            Tuple of (assistant_text, error_message). One will be None.
            If assistant_text is None, error_message will contain the error.
        """
        self.logger.debug('call_llm: built prompt length=%s chars', len(prompt))
        
        try:
            api_key = os.environ.get('GOOGLE_API_KEY') or os.environ.get('GENAI_API_KEY')
            model_name = os.environ.get('GENAI_MODEL', 'gemini-1.5-pro')
            
            if not api_key:
                self.logger.debug('call_llm: no API key configured')
                return None, 'no_api_key_configured'
            
            try:
                import google.generativeai as genai
                genai.configure(api_key=api_key)
                self.logger.debug('call_llm: configured genai with api key')
                
                # Use the modern GenerativeModel API
                model = genai.GenerativeModel(model_name)
                self.logger.debug('call_llm: calling %s', model_name)
                
                response = model.generate_content(
                    prompt,
                    generation_config={'temperature': 0.2}
                )
                self.logger.debug('call_llm: genai response received')
                
                if response and response.text:
                    assistant_text = response.text
                    self.logger.debug('call_llm: extracted assistant_text length=%s', len(assistant_text))
                    return assistant_text, None
                else:
                    self.logger.debug('call_llm: empty response from genai')
                    return None, 'empty_response'
                    
            except Exception as e:
                self.logger.exception('call_llm: error calling google.generativeai')
                return None, f'genai_error: {str(e)[:100]}'
        except Exception:
            self.logger.exception('call_llm: unexpected error during LLM call')
            return None, 'unexpected_error'

    def save_messages_to_db(self, user_text: str, assistant_text: str) -> None:
        """Persist user and assistant messages to the database.
        
        Args:
            user_text: The user's message
            assistant_text: The assistant's response
        """
        try:
            ChatMessage.objects.create(book=self.book, text=user_text)
            # Ensure assistant_text is a string before saving
            assistant_msg = str(assistant_text) if assistant_text else "(no response)"
            ChatMessage.objects.create(book=self.book, text=assistant_msg)
        except Exception:
            self.logger.exception('save_messages_to_db: failed to save chat messages to database')

    def get_sources(self, contexts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Extract and format source information from contexts.
        
        Returns enhanced source information including page, line numbers, and hierarchy.
        
        Args:
            contexts: List of context chunks
            
        Returns:
            List of source dicts with:
            - 'text': The source text
            - 'id': The chunk ID
            - 'page_start': Starting page number
            - 'page_end': Ending page number
            - 'line_start': Starting line number
            - 'line_end': Ending line number
            - 'hierarchy': Dict of level_0, level_1, ... keys with hierarchy titles
        """
        def _format_citation(meta: Dict[str, Any]) -> str:
            # Build a human-friendly citation string from metadata
            try:
                levels = [meta.get(k) for k in sorted([k for k in meta.keys() if k.startswith('level_')])]
                levels = [l for l in levels if l]
                title_part = ' / '.join(levels) if levels else None
                ps = meta.get('page_start')
                pe = meta.get('page_end')
                ls = meta.get('line_start')
                le = meta.get('line_end')
                page_part = f"pp. {ps}-{pe}" if ps and pe else (f"p. {ps}" if ps else '')
                line_part = f"lines {ls}-{le}" if ls and le else (f"lines {ls}" if ls else '')
                parts = []
                if title_part:
                    parts.append(title_part)
                if page_part:
                    parts.append(page_part)
                if line_part:
                    parts.append(line_part)
                return ' — '.join(parts) if parts else ''
            except Exception:
                return ''

        sources = []
        for c in contexts[:3]:
            meta = c.get('metadata') or {}
            # Remove internal-only keys before returning to UI
            meta_filtered = {k: v for k, v in (meta.items() if isinstance(meta, dict) else []) if k != 'book_id'}

            citation = _format_citation(meta_filtered)

            source = {
                'text': c.get('text'),
                # NOTE: we intentionally do NOT include the raw chunk 'id' here to avoid
                # exposing internal identifiers to users. If you need internal ids for
                # debugging, check the 'debug' payload which still contains them.
                'citation': citation,
                'metadata': meta_filtered,
                'page_start': meta_filtered.get('page_start'),
                'page_end': meta_filtered.get('page_end'),
                'line_start': meta_filtered.get('line_start'),
                'line_end': meta_filtered.get('line_end'),
            }

            sources.append(source)

        return sources

    def get_debug_info(self, prompt: str, contexts: List[Dict[str, Any]], llm_error: Optional[str]) -> Dict[str, Any]:
        """Build debug information for response.
        
        Args:
            prompt: The full prompt sent to LLM
            contexts: Retrieved contexts
            llm_error: Any error from LLM call
            
        Returns:
            Debug info dict
        """
        return {
            'prompt_snippet': (prompt[:1000] + '...') if len(prompt) > 1000 else prompt,
            'contexts': [
                {
                    'id': c.get('id'),
                    'meta': c.get('metadata'),
                    'text_snippet': (c.get('text') or '')[:500]
                }
                for c in contexts
            ],
            'llm_error': llm_error,
        }

    def process_chat_request(self, text: str, page: int) -> Dict[str, Any]:
        """Process a complete chat request from user query to response.
        
        This is the main orchestration method that coordinates all steps:
        1. Retrieve relevant context via RAG
        2. Load conversation history
        3. Build prompt
        4. Call LLM
        5. Save messages to DB
        6. Return response with sources and debug info
        
        Args:
            text: The user's query text
            page: The page number to search within
            
        Returns:
            Dict with keys: answer, sources, history, debug
        """
        # RAG: get top 3 chunks for this book/page
        contexts = self.retrieve_context(page, text, top_k=3)
        
        # Load conversation history from session (scoped to book+page)
        history = self.get_conversation_history(page)
        
        # Append user's message to history
        history.append({'role': 'user', 'text': text})
        
        # Build prompt for LLM
        prompt = self.build_prompt(contexts, history, text)
        
        # Call LLM
        assistant_text, llm_error = self.call_llm(prompt)
        
        self.logger.debug('process_chat_request: assistant_text present=%s llm_error=%s', bool(assistant_text), llm_error)
        
        # Fallback if no LLM response
        if not assistant_text:
            assistant_text = "I'm unable to process your question at the moment. The AI service is not available. Please try again later or check your API configuration."
        
        # Save assistant reply to history and session
        history.append({'role': 'assistant', 'text': assistant_text})
        self.save_conversation_history(page, history)
        
        # Persist messages to DB
        self.save_messages_to_db(text, assistant_text)
        
        # Prepare response
        sources = self.get_sources(contexts)
        debug = self.get_debug_info(prompt, contexts, llm_error)
        
        return {
            'answer': assistant_text,
            'sources': sources,
            'history': history,
            'debug': debug,
        }
