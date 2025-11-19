# TODO: Implement Visual Search with ResNet50

## Current Status
- Visual search upgraded to ResNet50 for 2048D feature extraction.

## Tasks
- [x] Update `bookstore_project/books/visual_search.py`:
  - [x] Import TensorFlow/Keras modules.
  - [x] Add ResNet50 model loading (pre-trained, remove top layer).
  - [x] Modify `extract_features_from_image` to use ResNet50 preprocessing (224x224, preprocess_input) and predict 2048D features.
  - [x] Update `find_similar_books_enhanced` to use cosine similarity with 20% threshold, return top_k with similarity percentages.
  - [x] Ensure features are stored as lists in JSONField.
  - [x] Update legacy functions for backward compatibility.
- [x] Test the visual search implementation.
- [x] Populate `image_features` for existing books if needed.

## Dependent Files
- `bookstore_project/books/visual_search.py`

## Notes
- Requirements include TensorFlow 2.16.1.
- Models have `image_features` JSONField.
- Views have `api_visual_search` endpoint with logging.
