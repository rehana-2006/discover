document.addEventListener('DOMContentLoaded', () => {
    const sidebarToggle = document.getElementById('sidebar-toggle');
    const sidebar = document.getElementById('sidebar');
    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', () => {
            sidebar.classList.toggle('open');
        });
    }

    // Search suggestions
    const searchInput = document.getElementById('global-search-input');
    const suggestionsBox = document.getElementById('search-suggestions');
    let debounceTimer = null;

    if (searchInput && suggestionsBox) {
        searchInput.addEventListener('input', () => {
            clearTimeout(debounceTimer);
            const q = searchInput.value.trim();
            if (q.length < 2) {
                suggestionsBox.classList.remove('visible');
                suggestionsBox.innerHTML = '';
                return;
            }
            debounceTimer = setTimeout(async () => {
                try {
                    const resp = await fetch(`/search/suggestions/?q=${encodeURIComponent(q)}`);
                    if (!resp.ok) return;
                    const data = await resp.json();
                    if (!data.suggestions || data.suggestions.length === 0) {
                        suggestionsBox.classList.remove('visible');
                        return;
                    }
                    suggestionsBox.innerHTML = '';
                    data.suggestions.forEach((item) => {
                        const a = document.createElement('a');
                        a.className = 'search-suggestion-item';
                        a.href = `/search/?q=${encodeURIComponent(item)}`;
                        a.textContent = item;
                        suggestionsBox.appendChild(a);
                    });
                    suggestionsBox.classList.add('visible');
                } catch (err) {
                    // Ignore transient network errors
                }
            }, 220);
        });

        document.addEventListener('click', (e) => {
            if (!e.target.closest('.search-form')) {
                suggestionsBox.classList.remove('visible');
            }
        });
    }
});

function getCsrfToken() {
    const cookie = document.cookie
        .split('; ')
        .find((row) => row.startsWith('csrftoken='));
    return cookie ? decodeURIComponent(cookie.split('=')[1]) : '';
}
