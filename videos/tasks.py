from .processing import process_video


def enqueue_video_processing(video_id):
    """Run video processing (synchronous in dev; swap for Celery .delay() in prod)."""
    return process_video(video_id)
