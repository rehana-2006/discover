document.addEventListener('DOMContentLoaded', () => {
    const buttons = document.querySelectorAll('.js-interact');
    buttons.forEach((btn) => {
        btn.addEventListener('click', async () => {
            const url = btn.dataset.url;
            const type = btn.dataset.type;
            try {
                const resp = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': getCsrfToken(),
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                });
                if (!resp.ok) return;
                const data = await resp.json();

                const likeEl = document.getElementById('like-count');
                const dislikeEl = document.getElementById('dislike-count');
                if (likeEl) likeEl.textContent = data.like_count;
                if (dislikeEl) dislikeEl.textContent = data.dislike_count;

                if (type === 'like' || type === 'dislike' || type === 'save') {
                    btn.classList.toggle('btn-primary', data.active);
                    btn.classList.toggle('btn-secondary', !data.active);
                    if (type === 'save') {
                        btn.textContent = data.active ? 'Saved' : 'Save';
                    }
                    if (type === 'like' && data.active) {
                        const dislikeBtn = document.querySelector('.js-interact[data-type="dislike"]');
                        if (dislikeBtn) {
                            dislikeBtn.classList.remove('btn-primary');
                            dislikeBtn.classList.add('btn-secondary');
                        }
                    }
                    if (type === 'dislike' && data.active) {
                        const likeBtn = document.querySelector('.js-interact[data-type="like"]');
                        if (likeBtn) {
                            likeBtn.classList.remove('btn-primary');
                            likeBtn.classList.add('btn-secondary');
                        }
                    }
                } else if (type === 'share') {
                    if (navigator.clipboard) {
                        navigator.clipboard.writeText(window.location.href).catch(() => {});
                    }
                    btn.textContent = 'Link copied!';
                    setTimeout(() => { btn.textContent = 'Share'; }, 2000);
                } else if (type === 'not_interested') {
                    btn.textContent = 'Feedback saved';
                    btn.disabled = true;
                }
            } catch (err) {
                // Ignore network errors
            }
        });
    });
});
