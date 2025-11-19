from django import template

register = template.Library()

@register.filter
def get_item(dictionary, key):
    return dictionary.get(key, False)

@register.filter
def get_rating(user_book, buyer):
    """Get the rating for a user book by a specific buyer"""
    if user_book:
        return user_book.sellerrating_set.filter(buyer=buyer).first()
    return None
