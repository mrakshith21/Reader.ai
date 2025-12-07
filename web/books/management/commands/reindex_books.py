from django.core.management.base import BaseCommand, CommandError

from books.models import Book


class Command(BaseCommand):
    help = 'Reindex books embeddings (optionally for a single book)'

    def add_arguments(self, parser):
        parser.add_argument('--book-id', type=int, help='ID of the book to reindex')
        parser.add_argument('--background', action='store_true', help='Run indexing in background threads')

    def handle(self, *args, **options):
        book_id = options.get('book_id')
        background = options.get('background')

        try:
            from books import embeddings
        except Exception as e:
            raise CommandError(f'Could not import embeddings module: {e}')

        if book_id:
            try:
                book = Book.objects.get(pk=book_id)
            except Book.DoesNotExist:
                raise CommandError(f'Book {book_id} does not exist')
            self.stdout.write(f'Reindexing book {book_id}...')
            if background:
                embeddings.enqueue_index_book(book_id)
                self.stdout.write('Enqueued background indexing')
            else:
                embeddings.index_book(book_id)
                self.stdout.write('Done')
            return

        qs = Book.objects.all().order_by('pk')
        self.stdout.write(f'Reindexing {qs.count()} books')
        for b in qs:
            self.stdout.write(f' - {b.pk}: {b.title or "(no title)"}')
            if background:
                embeddings.enqueue_index_book(b.pk)
            else:
                embeddings.index_book(b.pk)

        self.stdout.write('Finished')
