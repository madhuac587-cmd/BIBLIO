import os
import django
import logging

logger = logging.getLogger(__name__)

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bookstore.settings')
django.setup()

from django.conf import settings
from django.db.models import Q
from books.models import Book, UserBook
from books.visual_search import extract_features_from_path, extract_features_from_url

def populate_book_features():
    """Populate image features for Book model using ResNet50."""
    logger.info("Populating image features for Book model...")
    books = Book.objects.filter(image_features__isnull=True).exclude(Q(image__isnull=True) & Q(cover_image_url__isnull=True))
    updated_count = 0

    for book in books:
        try:
            if book.image:
                image_path = book.image.path
                features = extract_features_from_path(image_path)
            elif book.cover_image_url:
                if book.cover_image_url.startswith('/media/'):
                    # It's a relative path, convert to full path
                    image_path = os.path.join(settings.MEDIA_ROOT, book.cover_image_url.lstrip('/'))
                    features = extract_features_from_path(image_path)
                else:
                    features = extract_features_from_url(book.cover_image_url)
            else:
                continue
            if features:
                book.image_features = features
                book.save()
                updated_count += 1
                logger.info(f"Updated features for book: {book.title}")
            else:
                logger.warning(f"Failed to extract features for book: {book.title}")
        except Exception as e:
            logger.error(f"Error processing book {book.title}: {e}")

    logger.info(f"Updated {updated_count} books with image features")

def populate_user_book_features():
    """Populate image features for UserBook model using ResNet50."""
    logger.info("Populating image features for UserBook model...")
    user_books = UserBook.objects.filter(image_features__isnull=True, is_available=True).exclude(cover_image__isnull=True)
    updated_count = 0

    for user_book in user_books:
        try:
            image_path = user_book.cover_image.path
            features = extract_features_from_path(image_path)
            if features:
                user_book.image_features = features
                user_book.save()
                updated_count += 1
                logger.info(f"Updated features for user book: {user_book.title}")
            else:
                logger.warning(f"Failed to extract features for user book: {user_book.title}")
        except Exception as e:
            logger.error(f"Error processing user book {user_book.title}: {e}")

    logger.info(f"Updated {updated_count} user books with image features")

if __name__ == '__main__':
    populate_book_features()
    populate_user_book_features()
    logger.info("Image features population completed!")
