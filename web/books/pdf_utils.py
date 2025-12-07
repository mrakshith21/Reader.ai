"""Utilities for extracting structured information from PDFs."""

import logging
from typing import List, Dict, Optional, Tuple, Any

logger = logging.getLogger(__name__)


class OutlineNode:
    """Represents a node in the PDF outline/TOC hierarchy.
    
    The hierarchy is extracted directly from the PDF outline structure.
    Levels are determined by the actual nesting in the PDF, not by predetermined names.
    """
    
    def __init__(self, title: str, page: Optional[int] = None, level: int = 0):
        """Initialize an outline node.
        
        Args:
            title: The title/text of this outline entry
            page: The 1-based page number this outline entry points to, or None if unknown
            level: The hierarchy depth level (0=root, 1=children of root, etc.)
        """
        self.title = title
        self.page = page
        self.level = level
        self.children: List[OutlineNode] = []
    
    def __repr__(self):
        return f"OutlineNode(title={self.title!r}, page={self.page}, level={self.level})"


def _resolve_outline_page(reader, outline_item: Any) -> Optional[int]:
    """Resolve a PDF outline item to a page number (1-based).
    
    Args:
        reader: The PdfReader instance
        outline_item: The outline item from reader.outline
        
    Returns:
        1-based page number, or None if unable to resolve
    """
    try:
        # If this is a Destination-like object, try reader.get_destination_page_number
        try:
            if hasattr(reader, 'get_destination_page_number'):
                # This accepts a Destination or similar and returns 0-based page index
                page_num = reader.get_destination_page_number(outline_item)
                if page_num is not None:
                    return int(page_num) + 1
        except Exception:
            pass

        # Try the common direct page attribute (may be an IndirectObject)
        if hasattr(outline_item, 'page'):
            try:
                page_ref = outline_item.page
                if page_ref is not None and hasattr(reader, 'get_page_number'):
                    page_num = reader.get_page_number(page_ref)
                    if page_num is not None:
                        return int(page_num) + 1
            except Exception:
                pass

        # Try via dictionary-style access for /Page or /Dest
        if hasattr(outline_item, 'get') and callable(outline_item.get):
            # Direct /Page reference (IndirectObject) is common
            try:
                page_ref = outline_item.get('/Page')
                if page_ref is not None and hasattr(reader, 'get_page_number'):
                    page_num = reader.get_page_number(page_ref)
                    if page_num is not None:
                        return int(page_num) + 1
            except Exception:
                pass

            # Fallback to /Dest if present
            try:
                dest = outline_item.get('/Dest')
                if dest is not None and isinstance(dest, list) and len(dest) > 0 and hasattr(reader, 'get_page_number'):
                    page_ref = dest[0]
                    page_num = reader.get_page_number(page_ref)
                    if page_num is not None:
                        return int(page_num) + 1
            except Exception:
                pass
    except Exception as e:
        logger.debug('_resolve_outline_page: could not resolve page: %s', e)
    
    return None


def extract_outline_hierarchy(reader) -> Tuple[List[OutlineNode], Dict[int, List[Tuple[int, str]]]]:
    """Extract the PDF outline hierarchy dynamically from the PDF structure.
    
    Returns the outline tree and a mapping of pages to their hierarchy paths.
    Hierarchy levels are based on nesting depth in the PDF, not predetermined names.
    
    Args:
        reader: The PdfReader instance
        
    Returns:
        Tuple of (outline_tree, page_hierarchy_map) where:
        - outline_tree: List of root OutlineNode objects
        - page_hierarchy_map: Dict mapping page (1-based) to list of (level, title) tuples
                             e.g., {5: [(0, 'Chapter 1'), (1, 'Section 1.1')]}
    """
    if not hasattr(reader, 'outline') or not reader.outline:
        logger.debug('extract_outline_hierarchy: PDF has no outline')
        return [], {}
    
    outline_items = reader.outline
    # We'll flatten the outline into a list of records (level, page, title)
    flat_nodes: List[Dict[str, Any]] = []

    def _flatten(items, level: int = 0):
        for item in items:
            # If the item is a nested list, increase level and flatten its contents
            if isinstance(item, list):
                _flatten(item, level + 1)
                continue

            try:
                title = None
                if hasattr(item, 'title'):
                    title = item.title
                elif isinstance(item, dict) and '/Title' in item:
                    title = item['/Title']
                else:
                    # Fallback
                    try:
                        title = item['/Title']
                    except Exception:
                        title = str(item)

                if isinstance(title, bytes):
                    title = title.decode('utf-8', errors='replace')
                title = str(title).strip()
                if not title:
                    continue

                page = _resolve_outline_page(reader, item)
                flat_nodes.append({'level': level, 'page': page, 'title': title})
                logger.debug('extract_outline_hierarchy: flattened node level=%s title=%r page=%s', level, title[:80], page)

                # Some outline implementations include a children list following the parent
                # If so, attempt to find and flatten them (they will be lists and handled above)
            except Exception as e:
                logger.debug('extract_outline_hierarchy: skipping item during flatten: %s', e)
                continue

    try:
        _flatten(outline_items, level=0)

        # Build page_hierarchy_map: for each page, pick the latest entry at each level
        page_hierarchy_map: Dict[int, List[Tuple[int, str]]] = {}
        if flat_nodes:
            max_level = max(n['level'] for n in flat_nodes)
            num_pages = len(getattr(reader, 'pages', []))
            for p in range(1, num_pages + 1):
                path: List[Tuple[int, str]] = []
                for lvl in range(0, max_level + 1):
                    # candidates at this level whose page is <= p
                    candidates = [n for n in flat_nodes if n['level'] == lvl and n.get('page') and n['page'] <= p]
                    if candidates:
                        # pick candidate with largest page <= p
                        chosen = max(candidates, key=lambda x: x['page'])
                        path.append((lvl, chosen['title']))
                if path:
                    page_hierarchy_map[p] = path

        # Build a minimal tree of OutlineNode for compatibility (not strictly necessary)
        # We'll create root nodes from level 0 entries and attach lower level nodes as children by level only
        root_nodes: List[OutlineNode] = []
        nodes_by_level: Dict[int, List[OutlineNode]] = {}
        for n in flat_nodes:
            node = OutlineNode(title=n['title'], page=n['page'], level=n['level'])
            nodes_by_level.setdefault(n['level'], []).append(node)
            if n['level'] == 0:
                root_nodes.append(node)

        # Note: attaching children precisely requires more PDF-specific handling; page_hierarchy_map is authoritative for lookups
        logger.debug('extract_outline_hierarchy: created flat outline entries=%d pages_with_hierarchy=%d', len(flat_nodes), len(page_hierarchy_map))
        return root_nodes, page_hierarchy_map
    except Exception as e:
        logger.exception('extract_outline_hierarchy: failed to extract outline: %s', e)
        return [], {}


def get_hierarchy_for_page(page: int, page_hierarchy_map: Dict[int, List[Tuple[int, str]]]) -> Dict[str, str]:
    """Get the hierarchy path for a specific page.
    
    Returns a dynamic dictionary based on the actual nesting levels in the PDF.
    Keys are 'level_0', 'level_1', 'level_2', etc.
    
    Args:
        page: The page number (1-based)
        page_hierarchy_map: From extract_outline_hierarchy()
        
    Returns:
        Dict mapping 'level_N' to title strings
    """
    hierarchy = {}
    if not page_hierarchy_map:
        return hierarchy

    # If exact page mapping exists, use it
    if page in page_hierarchy_map:
        path = page_hierarchy_map[page]
        for level, title in path:
            hierarchy[f'level_{level}'] = title
        return hierarchy

    # Otherwise, find the nearest page <= requested page that has a mapping
    candidate_pages = [p for p in page_hierarchy_map.keys() if p <= page]
    if not candidate_pages:
        return hierarchy
    nearest = max(candidate_pages)
    path = page_hierarchy_map.get(nearest, [])
    for level, title in path:
        hierarchy[f'level_{level}'] = title
    return hierarchy


def get_line_range_for_chunk(full_text: str, chunk_start: int, chunk_end: int) -> Tuple[int, int]:
    """Get 1-based line numbers for a character range in text.
    
    Args:
        full_text: The complete page text
        chunk_start: Starting character position
        chunk_end: Ending character position
        
    Returns:
        Tuple of (start_line, end_line) both 1-based
    """
    start_line = full_text[:chunk_start].count('\n') + 1
    end_line = full_text[:chunk_end].count('\n') + 1
    return start_line, end_line
