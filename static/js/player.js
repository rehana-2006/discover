document.addEventListener('DOMContentLoaded', () => {
    const player = document.getElementById('video-player');
    if (!player) return;

    const videoId = player.dataset.videoId;
    const resumeAt = parseInt(player.dataset.resumePosition || '0', 10);
    const speedSelect = document.getElementById('playback-speed');
    let lastSentAt = Date.now();
    let skipRecorded = false;

    if (resumeAt > 2) {
        player.addEventListener('loadedmetadata', () => {
            if (player.duration && resumeAt < player.duration - 3) {
                player.currentTime = resumeAt;
            }
        }, { once: true });
    }

    if (speedSelect) {
        speedSelect.addEventListener('change', () => {
            player.playbackRate = parseFloat(speedSelect.value);
        });
    }

    function sendProgress(completed = false) {
        const now = Date.now();
        const delta = Math.min(30, Math.max(0, Math.round((now - lastSentAt) / 1000)));
        lastSentAt = now;
        const position = Math.floor(player.currentTime || 0);

        fetch(`/videos/${videoId}/progress/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken(),
            },
            body: JSON.stringify({ position, delta, completed }),
        }).catch(() => {});
    }

    player.addEventListener('play', () => {
        lastSentAt = Date.now();
    });

    const interval = setInterval(() => {
        if (!player.paused && !player.ended) {
            sendProgress(false);
        }
    }, 5000);

    player.addEventListener('pause', () => {
        sendProgress(false);
    });

    player.addEventListener('ended', () => {
        sendProgress(true);
        clearInterval(interval);
    });

    // Record skip if authenticated user leaves very early after starting playback
    window.addEventListener('beforeunload', () => {
        if (!player.ended && player.currentTime > 0 && player.currentTime < 8 && !skipRecorded) {
            skipRecorded = true;
            const blob = new Blob([JSON.stringify({ position: Math.floor(player.currentTime), delta: 1, completed: false })], {
                type: 'application/json',
            });
            navigator.sendBeacon(`/videos/${videoId}/progress/`, blob);
        }
    });
});
