import os
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bookstore.settings')
django.setup()

from books.models import Book

def display_top_books():
    books = Book.objects.all()[:10]
    print("Top 10 Books in the Database:")
    print("=" * 50)
    for i, book in enumerate(books, 1):
        print(f"{i}. {book.title}")
        print(f"   Author: {book.author}")
        print(f"   Category: {book.category}")
        print(f"   Price: ${book.price}")
        print(f"   Rating: {book.rating}/5")
        print()

if __name__ == '__main__':
    display_top_books()
