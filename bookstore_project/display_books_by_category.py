import os
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bookstore.settings')
django.setup()

from books.models import Book
from collections import defaultdict

def display_books_by_category():
    books = Book.objects.all()
    categories = defaultdict(list)

    for book in books:
        categories[book.category].append(book)

    print("Books by Category:")
    print("=" * 50)

    for category, book_list in sorted(categories.items()):
        print(f"\n{category} ({len(book_list)} books):")
        for book in book_list[:5]:  # Show first 5 books per category
               print(f"  - {book.title} by {book.author}")
        if len(book_list) > 5:
            print(f"  ... and {len(book_list) - 5} more")

if __name__ == '__main__':
    display_books_by_category()
