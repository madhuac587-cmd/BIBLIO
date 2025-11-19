from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib import messages
from django.db.models import Q, Avg
from django.views.decorators.cache import cache_page
from django.core.cache import cache
from django.utils.cache import get_cache_key
from django.utils import timezone
from django.conf import settings
from django.http import JsonResponse, HttpResponse
from django.template.loader import get_template
from django.core.mail import send_mail
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import Book, Review, Order, Wishlist, UserBook, ChatMessage, BookClubPost, RecentlyViewed, Deal, SellerRating, UserProfile, BookClubComment, BookClubPostLike, BookClubCommentLike
from .serializers import BookSerializer
from django.conf import settings
import razorpay
import random
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from io import BytesIO
from datetime import datetime
import imagehash
from PIL import Image
import numpy as np
from .ai_recommendation import get_recommendations
from .visual_search import find_similar_books_enhanced
from .models import PaymentEvent

import logging

logger = logging.getLogger(__name__)

def home(request):
    logger.info(f"Request: {request.method} {request.path}")
    # Get featured books, recent books, etc.
    featured_books = Book.objects.filter(is_featured=True)[:6]
    recent_books = Book.objects.order_by('-id')[:6]
    top_rated = Book.objects.order_by('-rating')[:10]  # Top 10 rated books
    best_sellers = Book.objects.order_by('-total_sold')[:10]  # Top 10 best sellers

    # Get active deals
    active_deals = Deal.objects.filter(
        is_active=True,
        start_date__lte=timezone.now(),
        end_date__gte=timezone.now()
    )[:4]  # Limit to 4 deals for display

    # Get user recommendations if logged in
    recommendations = []
    if request.user.is_authenticated:
        try:
            recommendations = get_recommendations(None, user_id=request.user.id)[:5]
        except:
            recommendations = []

    return render(request, 'books/home.html', {
        'featured_books': featured_books,
        'recent_books': recent_books,
        'top_books': top_rated,  # Renamed to top_books for template
        'best_sellers': best_sellers,
        'active_deals': active_deals,
        'recommendations': recommendations,
    })

def post_detail(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    post = get_object_or_404(BookClubPost, pk=pk)
    comments = post.comments.all().order_by('created_at')
    comment_likes = {}
    if request.user.is_authenticated:
        for comment in comments:
            comment_likes[comment.id] = BookClubCommentLike.objects.filter(
                user=request.user, comment=comment
            ).exists()
    return render(request, 'books/post_detail.html', {
        'post': post,
        'comments': comments,
        'comment_likes': comment_likes
    })

@login_required
def create_post(request):
    logger.info(f"Request: {request.method} {request.path}")
    if request.method == 'POST':
        title = request.POST.get('title')
        content = request.POST.get('content')
        BookClubPost.objects.create(
            author=request.user,
            title=title,
            content=content
        )
        messages.success(request, "Post created successfully!")
        return redirect('book_club')
    return render(request, 'books/create_post.html')

@login_required
def create_comment(request, post_id):
    logger.info(f"Request: {request.method} {request.path}")
    post = get_object_or_404(BookClubPost, pk=post_id)
    if request.method == 'POST':
        content = request.POST.get('content')
        BookClubComment.objects.create(
            post=post,
            author=request.user,
            content=content
        )
        messages.success(request, "Comment added successfully!")
    return redirect('post_detail', pk=post_id)

@login_required
def like_post(request, post_id):
    logger.info(f"Request: {request.method} {request.path}")
    post = get_object_or_404(BookClubPost, pk=post_id)
    like, created = BookClubPostLike.objects.get_or_create(
        user=request.user,
        post=post
    )
    if not created:
        like.delete()
    return JsonResponse({'likes': post.like_count})

@login_required
def like_comment(request, comment_id):
    logger.info(f"Request: {request.method} {request.path}")
    comment = get_object_or_404(BookClubComment, pk=comment_id)
    like, created = BookClubCommentLike.objects.get_or_create(
        user=request.user,
        comment=comment
    )
    if not created:
        like.delete()
    return JsonResponse({'likes': comment.like_count})

@api_view(['GET'])
def api_welcome(request):
    logger.info(f"Request: {request.method} {request.path}")
    return Response({'message': 'Welcome to the BiblioTrack API!'})

@api_view(['GET'])
def api_hello(request):
    logger.info(f"Request: {request.method} {request.path}")
    return Response({'message': 'Hello from BiblioTrack API!'})

@api_view(['GET'])
def api_recommendations(request):
    logger.info(f"Request: {request.method} {request.path}")
    book_id = request.GET.get('book_id')
    if not book_id:
        return Response({'error': 'book_id parameter is required'}, status=400)

    try:
        book_id = int(book_id)
        recommendations = get_recommendations(book_id)
        serializer = BookSerializer(recommendations, many=True)
        return Response({'recommendations': serializer.data})
    except ValueError:
        return Response({'error': 'Invalid book_id'}, status=400)
    except Exception as e:
        logger.error(f"Error in api_recommendations: {e}")
        return Response({'error': 'Internal server error'}, status=500)

@api_view(['POST'])
def api_chatbot(request):
    logger.info(f"Request: {request.method} {request.path}")
    query = request.data.get('query')
    if not query:
        return Response({'error': 'query parameter is required'}, status=400)

    from .chatbot_utils import get_chatbot_response
    response = get_chatbot_response(query, request.user.id if request.user.is_authenticated else None)
    return Response({'response': response})

def book_list(request):
    logger.info(f"Request: {request.method} {request.path}")
    books = Book.objects.all()

    # Handle visual search results
    visual_results = request.GET.getlist('visual_result')
    is_visual_search = request.GET.get('visual_search') == 'true'

    if visual_results and is_visual_search:
        # Filter books to only show visual search results
        books = books.filter(id__in=visual_results)
        # Order by the order they appeared in visual search
        from django.db.models import Case, When
        preserved_order = Case(*[When(id=id_val, then=pos) for pos, id_val in enumerate(visual_results)])
        books = books.order_by(preserved_order)
    else:
        # Regular search and filtering
        # Search by query if provided
        query = request.GET.get('q')
        if query:
            books = books.filter(
                Q(title__icontains=query) |
                Q(author__icontains=query) |
                Q(description__icontains=query)
            )

        # Filter by category if provided
        category = request.GET.get('category')
        if category:
            books = books.filter(category__iexact=category)

        # Filter by genre if provided
        genre = request.GET.get('genre')
        if genre:
            books = books.filter(genre__iexact=genre)

        # Filter by author if provided
        author = request.GET.get('author')
        if author:
            books = books.filter(author__icontains=author)

        # Sort books
        sort_by = request.GET.get('sort', 'title')
        if sort_by == 'price':
            books = books.order_by('price')
        elif sort_by == 'rating':
            books = books.order_by('-rating')
        elif sort_by == 'popularity':
            books = books.order_by('-total_sold')
        else:
            books = books.order_by('title')

    return render(request, 'books/book_list.html', {
        'books': books,
        'is_visual_search': is_visual_search,
        'search_query': request.GET.get('q', ''),
        'visual_results_count': len(visual_results) if visual_results else 0
    })

def book_detail(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    book = get_object_or_404(Book, pk=pk)
    return render(request, 'books/book_detail.html', {'book': book})

@login_required
def add_review(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    book = get_object_or_404(Book, pk=pk)
    if request.method == 'POST':
        rating = request.POST.get('rating')
        comment = request.POST.get('comment')
        Review.objects.create(book=book, user=request.user, rating=rating, comment=comment)
        return redirect('book_detail', pk=pk)
    return render(request, 'books/add_review.html', {'book': book})

def book_club(request):
    logger.info(f"Request: {request.method} {request.path}")
    posts = BookClubPost.objects.all().order_by('-created_at')
    return render(request, 'books/book_club.html', {'posts': posts})

def signup(request):
    logger.info(f"Request: {request.method} {request.path}")
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        User.objects.create_user(username=username, email=email, password=password)
        return redirect('login')
    return render(request, 'books/signup.html')

def login_view(request):
    logger.info(f"Request: {request.method} {request.path}")
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('home')
    return render(request, 'books/login.html')

def logout_view(request):
    logger.info(f"Request: {request.method} {request.path}")
    logout(request)
    return redirect('home')

def forgot_password(request):
    logger.info(f"Request: {request.method} {request.path}")
    if request.method == 'POST':
        email = request.POST.get('email')
        # send otp logic
        return redirect('verify_otp')
    return render(request, 'books/forgot_password.html')

def verify_otp(request):
    logger.info(f"Request: {request.method} {request.path}")
    if request.method == 'POST':
        otp = request.POST.get('otp')
        # verify otp
        return redirect('login')
    return render(request, 'books/verify_otp.html')

@login_required
def user_dashboard(request):
    logger.info(f"Request: {request.method} {request.path}")
    orders = Order.objects.filter(user=request.user)
    return render(request, 'books/dashboard.html', {'orders': orders})

@login_required
def cart(request):
    logger.info(f"Request: {request.method} {request.path}")
    cart_items = Order.objects.filter(user=request.user, status='cart')
    total = sum(item.total_price for item in cart_items)
    return render(request, 'books/cart.html', {'cart_items': cart_items, 'total': total})

@login_required
def checkout(request):
    logger.info(f"Request: {request.method} {request.path}")
    # checkout logic
    return render(request, 'books/checkout.html')

@login_required
def update_cart(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    order = get_object_or_404(Order, pk=pk, user=request.user, status='cart')
    if request.method == 'POST':
        quantity = int(request.POST.get('quantity', 1))
        if quantity > 0:
            order.quantity = quantity
            order.save()
            messages.success(request, "Cart updated successfully!")
        else:
            order.delete()
            messages.success(request, "Item removed from cart!")
    return redirect('cart')

@login_required
def remove_from_cart(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    order = get_object_or_404(Order, pk=pk, user=request.user, status='cart')
    order.delete()
    messages.success(request, "Item removed from cart!")
    return redirect('cart')

@login_required
def add_to_cart(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    book = get_object_or_404(Book, pk=pk)
    # Check if item already in cart
    existing_order = Order.objects.filter(user=request.user, book=book, status='cart').first()
    if existing_order:
        existing_order.quantity += 1
        existing_order.save()
    else:
        Order.objects.create(user=request.user, book=book, quantity=1, status='cart')
    messages.success(request, f"{book.title} added to cart!")
    return redirect('cart')

@login_required
def buy_now(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    book = get_object_or_404(Book, pk=pk)
    # buy now logic
    return redirect('checkout')

@login_required
def add_to_wishlist(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    book = get_object_or_404(Book, pk=pk)
    Wishlist.objects.get_or_create(user=request.user, book=book)
    return redirect('book_detail', pk=pk)

@login_required
def remove_from_wishlist(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    book = get_object_or_404(Book, pk=pk)
    Wishlist.objects.filter(user=request.user, book=book).delete()
    return redirect('wishlist')

@login_required
def wishlist(request):
    logger.info(f"Request: {request.method} {request.path}")
    wishlist_items = Wishlist.objects.filter(user=request.user)
    return render(request, 'books/wishlist.html', {'wishlist_items': wishlist_items})

@login_required
def order_confirmation(request, order_id):
    logger.info(f"Request: {request.method} {request.path}")
    order = get_object_or_404(Order, id=order_id)
    return render(request, 'books/order_confirmation.html', {'order': order})

@api_view(['GET'])
def api_book_list(request):
    logger.info(f"Request: {request.method} {request.path}")
    books = Book.objects.all()
    serializer = BookSerializer(books, many=True)
    return Response({'books': serializer.data})

@api_view(['GET'])
def api_chat_messages(request):
    logger.info(f"Request: {request.method} {request.path}")
    messages = ChatMessage.objects.all()
    # serializer
    return Response({'messages': []})

@api_view(['POST'])
def api_send_chat_message(request):
    logger.info(f"Request: {request.method} {request.path}")
    # send message
    return Response({'status': 'ok'})

@api_view(['POST'])
def api_visual_search(request):
    logger.info(f"Request: {request.method} {request.path}")
    if 'image' not in request.FILES:
        return Response({'error': 'No image provided'}, status=400)

    image_file = request.FILES['image']
    try:
        # Use the visual search function
        similar_books = find_similar_books_enhanced(image_file, top_k=12)
        # Process results with similarity percentages
        results = []
        for item in similar_books:
            if len(item) >= 3:
                book, similarity_percentage, book_type = item
                serializer = BookSerializer(book)
                result = serializer.data
                result['similarity_percentage'] = round(similarity_percentage, 2)
                result['book_type'] = book_type
                results.append(result)
        return Response({'results': results})
    except Exception as e:
        logger.error(f"Error in visual search: {e}")
        return Response({'error': 'Failed to process image'}, status=500)

@api_view(['POST'])
def api_process_payment(request):
    logger.info(f"Request: {request.method} {request.path}")
    # process payment
    return Response({'status': 'ok'})

@api_view(['POST'])
def api_payment_webhook(request):
    logger.info(f"Request: {request.method} {request.path}")
    # webhook
    return Response({'status': 'ok'})

@login_required
def sell_book(request):
    logger.info(f"Request: {request.method} {request.path}")
    if request.method == 'POST':
        # create user book
        return redirect('my_listings')
    return render(request, 'books/sell_book.html')

@login_required
def my_listings(request):
    logger.info(f"Request: {request.method} {request.path}")
    user_books = UserBook.objects.filter(seller=request.user)
    return render(request, 'books/my_listings.html', {'user_books': user_books})

@login_required
def edit_listing(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    user_book = get_object_or_404(UserBook, pk=pk, seller=request.user)
    if request.method == 'POST':
        # update
        return redirect('my_listings')
    return render(request, 'books/edit_listing.html', {'user_book': user_book})

@login_required
def delete_listing(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    user_book = get_object_or_404(UserBook, pk=pk, seller=request.user)
    user_book.delete()
    return redirect('my_listings')

@login_required
def buy_user_book(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    user_book = get_object_or_404(UserBook, pk=pk)
    # buy logic
    return redirect('checkout')

@login_required
def user_book_detail(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    user_book = get_object_or_404(UserBook, pk=pk)
    return render(request, 'books/user_book_detail.html', {'user_book': user_book})

@login_required
def marketplace(request):
    logger.info(f"Request: {request.method} {request.path}")
    user_books = UserBook.objects.all()
    return render(request, 'books/marketplace.html', {'user_books': user_books})

@login_required
def add_to_comparison(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    # add to comparison
    return redirect('comparison')

@login_required
def remove_from_comparison(request, pk):
    logger.info(f"Request: {request.method} {request.path}")
    # remove from comparison
    return redirect('comparison')

@login_required
def comparison(request):
    logger.info(f"Request: {request.method} {request.path}")
    # comparison
    return render(request, 'books/comparison.html')

@login_required
def clear_comparison(request):
    logger.info(f"Request: {request.method} {request.path}")
    # clear
    return redirect('comparison')

@login_required
def rate_seller(request, user_book_id):
    logger.info(f"Request: {request.method} {request.path}")
    user_book = get_object_or_404(UserBook, pk=user_book_id)
    if request.method == 'POST':
        rating = request.POST.get('rating')
        SellerRating.objects.create(user=request.user, seller=user_book.seller, rating=rating)
        return redirect('user_book_detail', pk=user_book_id)
    return render(request, 'books/rate_seller.html', {'user_book': user_book})

# Customer Service Views
def help_center(request):
    logger.info(f"Request: {request.method} {request.path}")
    return render(request, 'books/help_center.html')

def shipping_info(request):
    logger.info(f"Request: {request.method} {request.path}")
    return render(request, 'books/shipping_info.html')

def returns_policy(request):
    logger.info(f"Request: {request.method} {request.path}")
    return render(request, 'books/returns_policy.html')

def track_order(request):
    logger.info(f"Request: {request.method} {request.path}")
    return render(request, 'books/track_order.html')

def contact_us(request):
    logger.info(f"Request: {request.method} {request.path}")
    return render(request, 'books/contact_us.html')

def categories(request):
    logger.info(f"Request: {request.method} {request.path}")
    from django.db.models import Count

    # Get all categories with book counts
    categories_data = Book.objects.values('category').annotate(
        count=Count('id')
    ).order_by('-count')

    # Define category icons (SVG paths)
    category_icons = {
        'Fiction': 'M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z',
        'Non-Fiction': 'M14 2H6c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z',
        'Romance': 'M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z',
        'Thriller & Mystery': 'M7 2v11h3v9l7-12h-4l4-8z',
        "Children's Books": 'M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z',
        'Self-Help': 'M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.94-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z',
        'Biographies': 'M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z',
        'Science & Technology': 'M9.4 16.6L4.8 12l4.6-4.6L8 6l-6 6 6 6 1.4-1.4zm5.2 0L19.2 12l-4.6-4.6L16 6l6 6-6 6-1.4-1.4z',
        'Exam Preparation': 'M9 11H7v2h2v-2zm4 0h-2v2h2v-2zm4 0h-2v2h2v-2zm2-7h-1V2h-2v2H4c-1.1 0-1.99.9-1.99 2L2 20c0 1.1.89 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 16H4V8h16v11z',
        'Academic & Textbooks': 'M8 16h8v2H8zm0-4h8v2H8zm6-10H6c-1.1 0-2 .9-2 2v16c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V8l-6-6zm4 18H6V4h7v5h5v13z',
        'Business & Economics': 'M16 6l2.29 2.29-4.88 4.88-4-4L2 16.59 3.41 18l6-6 4 4 6.3-6.29L22 12V6z',
        'Comics & Graphic Novels': 'M21 6v12c0 1.1-.9 2-2 2H5c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2h14c1.1 0 2 .9 2 2zM8.5 10c0 .8-.7 1.5-1.5 1.5S5.5 10.8 5.5 10 6.2 8.5 7 8.5 8.5 9.2 8.5 10zM12 10c0 .8-.7 1.5-1.5 1.5S9 10.8 9 10s.7-1.5 1.5-1.5S12 9.2 12 10zm3.5 0c0 .8-.7 1.5-1.5 1.5s-1.5-.7-1.5-1.5.7-1.5 1.5-1.5 1.5.7 1.5 1.5z',
        'Fantasy': 'M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z',
        'Literature & Classics': 'M4 6H2v14c0 1.1.9 2 2 2h14v-2H4V6zm16-4H8c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm-1 9H9V9h10v2zm-4 4H9v-2h6v2zm4-8H9V5h10v2z',
        'Health & Wellness': 'M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zM9 18H7v-7h2v7zm4 0h-2V8h2v10zm4 0h-2v-4h2v4zm2-12H5V5h14v1z',
        'History & Politics': 'M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z',
        'Travel': 'M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z',
        'Cookbooks': 'M8.1 13.34l2.83-2.83L3.91 3.5c-1.56 1.56-1.56 4.09 0 5.66l4.19 4.18zm6.78-1.81c1.53.71 3.68.21 5.27-1.38 1.91-1.91 2.28-4.65.81-6.12-1.46-1.46-4.2-1.1-6.12.81-1.59 1.59-2.09 3.74-1.38 5.27L3.7 19.87l1.41 1.41L12 14.41l6.88 6.88 1.41-1.41L13.41 13l1.47-1.47z',
        'Poetry': 'M14 17H4v2h10v-2zm6-8H4v2h16V9zM4 15h16v-2H4v2zM4 5v2h16V5H4z',
        'Art & Photography': 'M21 19V5c0-1.1-.9-2-2-2H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2zM8.5 13.5l2.5 3.01L14.5 12l4.5 6H5l3.5-4.5z',
    }

    # Get featured/popular categories (top 4)
    featured_categories = categories_data[:4]

    # Get recently viewed categories if user is authenticated
    recently_viewed = []
    if request.user.is_authenticated:
        from .models import RecentlyViewed
        recent_books = RecentlyViewed.objects.filter(user=request.user).order_by('-viewed_at')[:5]
        recent_categories = set()
        for rv in recent_books:
            if rv.book.category not in recent_categories:
                recent_categories.add(rv.book.category)
                if len(recent_categories) >= 3:  # Limit to 3 recent categories
                    break
        recently_viewed = list(recent_categories)

    return render(request, 'books/categories.html', {
        'categories': categories_data,
        'featured_categories': featured_categories,
        'recently_viewed': recently_viewed,
        'category_icons': category_icons,
    })
