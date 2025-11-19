// BooksWagon-Style Visual Search JavaScript

class VisualSearch {
    constructor() {
        this.modal = document.getElementById('visual-search-modal');
        this.resultsModal = document.getElementById('results-modal');
        this.visualSearchBtn = document.getElementById('visual-search-btn');
        this.closeModalBtn = document.getElementById('close-modal');
        this.closeResultsModalBtn = document.getElementById('close-results-modal');
        this.openCameraBtn = document.getElementById('open-camera-btn');
        this.chooseGalleryBtn = document.getElementById('choose-gallery-btn');
        this.cameraInput = document.getElementById('camera-input');
        this.galleryInput = document.getElementById('gallery-input');
        this.imagePreview = document.getElementById('image-preview');
        this.previewImg = document.getElementById('preview-img');
        this.uploadBtn = document.getElementById('upload-btn');
        this.retakeBtn = document.getElementById('retake-btn');
        this.loading = document.getElementById('loading');
        this.resultsContent = document.getElementById('results-content');

        this.currentImageFile = null;
        this.init();
    }

    init() {
        // Event listeners
        this.visualSearchBtn.addEventListener('click', () => this.openModal());
        this.closeModalBtn.addEventListener('click', () => this.closeModal());
        this.closeResultsModalBtn.addEventListener('click', () => this.closeResultsModal());
        this.openCameraBtn.addEventListener('click', () => this.openCamera());
        this.chooseGalleryBtn.addEventListener('click', () => this.openGallery());
        this.cameraInput.addEventListener('change', (e) => this.handleImageSelect(e));
        this.galleryInput.addEventListener('change', (e) => this.handleImageSelect(e));
        this.uploadBtn.addEventListener('click', () => this.uploadImage());
        this.retakeBtn.addEventListener('click', () => this.retakeImage());

        // Close modals when clicking outside
        this.modal.addEventListener('click', (e) => {
            if (e.target === this.modal) this.closeModal();
        });
        this.resultsModal.addEventListener('click', (e) => {
            if (e.target === this.resultsModal) this.closeResultsModal();
        });

        // Close on Escape key
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') {
                this.closeModal();
                this.closeResultsModal();
            }
        });
    }

    openModal() {
        this.modal.style.display = 'flex';
        document.body.style.overflow = 'hidden';
    }

    closeModal() {
        this.modal.style.display = 'none';
        document.body.style.overflow = 'auto';
        this.resetModal();
    }

    closeResultsModal() {
        this.resultsModal.style.display = 'none';
        document.body.style.overflow = 'auto';
    }

    openCamera() {
        this.cameraInput.click();
    }

    openGallery() {
        this.galleryInput.click();
    }

    handleImageSelect(event) {
        const file = event.target.files[0];
        if (file && file.type.startsWith('image/')) {
            this.currentImageFile = file;
            this.showImagePreview(file);
        }
    }

    showImagePreview(file) {
        const reader = new FileReader();
        reader.onload = (e) => {
            this.previewImg.src = e.target.result;
            this.imagePreview.style.display = 'block';
            this.loading.style.display = 'none';
        };
        reader.readAsDataURL(file);
    }

    retakeImage() {
        this.imagePreview.style.display = 'none';
        this.currentImageFile = null;
        this.cameraInput.value = '';
        this.galleryInput.value = '';
    }

    async uploadImage() {
        if (!this.currentImageFile) return;

        this.imagePreview.style.display = 'none';
        this.loading.style.display = 'block';

        try {
            const formData = new FormData();
            formData.append('image', this.currentImageFile);

            // Compress image before upload
            const compressedFile = await this.compressImage(this.currentImageFile);
            formData.set('image', compressedFile);

            const response = await fetch('/api/visual-search/', {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': this.getCSRFToken()
                }
            });

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const data = await response.json();
            this.displayResults(data.results);

        } catch (error) {
            console.error('Upload failed:', error);
            this.showError('Failed to process image. Please try again.');
        } finally {
            this.loading.style.display = 'none';
        }
    }

    async compressImage(file) {
        return new Promise((resolve) => {
            const canvas = document.createElement('canvas');
            const ctx = canvas.getContext('2d');
            const img = new Image();

            img.onload = () => {
                // Calculate new dimensions (max 800px width/height)
                const maxSize = 800;
                let { width, height } = img;

                if (width > height) {
                    if (width > maxSize) {
                        height = (height * maxSize) / width;
                        width = maxSize;
                    }
                } else {
                    if (height > maxSize) {
                        width = (width * maxSize) / height;
                        height = maxSize;
                    }
                }

                canvas.width = width;
                canvas.height = height;

                ctx.drawImage(img, 0, 0, width, height);

                canvas.toBlob((blob) => {
                    resolve(new File([blob], file.name, {
                        type: 'image/jpeg',
                        lastModified: Date.now()
                    }));
                }, 'image/jpeg', 0.8);
            };

            img.src = URL.createObjectURL(file);
        });
    }

    displayResults(results) {
        this.closeModal();
        this.resultsModal.style.display = 'flex';

        if (!results || results.length === 0) {
            this.resultsContent.innerHTML = '<p>No similar books found. Try a different image.</p>';
            return;
        }

        const resultsHtml = results.map(result => `
            <a href="/books/${result.id}/" class="book-result">
                <img src="${result.image || '/static/images/no-image.png'}" alt="${result.title}" onerror="this.src='/static/images/no-image.png'">
                <div class="book-result-info">
                    <h4>${result.title}</h4>
                    <p>by ${result.author || 'Unknown Author'}</p>
                    <p>Category: ${result.category || 'N/A'}</p>
                    ${result.similarity_percentage ? `<span class="similarity-score">${result.similarity_percentage}% match</span>` : ''}
                </div>
            </a>
        `).join('');

        this.resultsContent.innerHTML = resultsHtml;
    }

    showError(message) {
        this.closeModal();
        this.resultsModal.style.display = 'flex';
        this.resultsContent.innerHTML = `<p style="color: #E23E57; text-align: center; padding: 40px;">${message}</p>`;
    }

    resetModal() {
        this.imagePreview.style.display = 'none';
        this.loading.style.display = 'none';
        this.currentImageFile = null;
        this.cameraInput.value = '';
        this.galleryInput.value = '';
    }

    getCSRFToken() {
        const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]');
        return csrfToken ? csrfToken.value : '';
    }

    // Utility method to check if device supports camera
    static isCameraSupported() {
        return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    }

    // Utility method to check if mobile device
    static isMobileDevice() {
        return /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent);
    }
}

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    new VisualSearch();
});

// Export for potential use in other scripts
window.VisualSearch = VisualSearch;
