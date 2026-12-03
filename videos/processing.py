import json
import mimetypes
import shutil
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files import File

from .models import Video, VideoFile


ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.m4v', '.mov', '.webm', '.mkv', '.avi'}


def validate_video_file_header(uploaded_file):
    """Validate upload size, extension, and file signature (magic bytes)."""
    if not uploaded_file:
        raise ValidationError('A video file is required.')

    max_size = getattr(settings, 'MAX_VIDEO_UPLOAD_SIZE', 500 * 1024 * 1024)
    if uploaded_file.size > max_size:
        raise ValidationError(
            f'Video file size must be under {max_size // (1024 * 1024)} MB.'
        )

    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValidationError(
            f'Unsupported video extension "{ext}". Allowed: {", ".join(sorted(ALLOWED_VIDEO_EXTENSIONS))}.'
        )

    header = uploaded_file.read(32)
    uploaded_file.seek(0)
    if len(header) < 12:
        raise ValidationError('Uploaded file is too small to be a valid video.')

    is_mp4_mov = header[4:8] == b'ftyp'
    is_webm_mkv = header.startswith(b'\x1a\x45\xdf\xa3')
    is_avi = header[:4] == b'RIFF' and header[8:12] == b'AVI '

    if not (is_mp4_mov or is_webm_mkv or is_avi):
        raise ValidationError('File content does not match a supported video format.')

    return uploaded_file


def probe_media(file_path):
    """Inspect video metadata using ffprobe when available."""
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        return {'available': False, 'has_video': True, 'duration': 0, 'width': 0, 'height': 0}

    cmd = [
        ffprobe,
        '-v', 'quiet',
        '-print_format', 'json',
        '-show_format',
        '-show_streams',
        str(file_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError(f'ffprobe failed: {result.stderr.strip()}')

    data = json.loads(result.stdout or '{}')
    streams = data.get('streams', [])
    video_streams = [s for s in streams if s.get('codec_type') == 'video']
    if not video_streams:
        raise ValueError('No video stream found in uploaded file.')

    v_stream = video_streams[0]
    fmt = data.get('format', {})
    raw_duration = fmt.get('duration') or v_stream.get('duration') or 0
    return {
        'available': True,
        'has_video': True,
        'duration': max(0, int(float(raw_duration))),
        'width': int(v_stream.get('width') or 0),
        'height': int(v_stream.get('height') or 0),
    }


def generate_thumbnail(video_path, output_path, timestamp_seconds=1):
    """Generate a JPEG thumbnail from the video using FFmpeg."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        return False

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        '-y',
        '-ss', str(timestamp_seconds),
        '-i', str(video_path),
        '-frames:v', '1',
        '-q:v', '2',
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return result.returncode == 0 and output_path.exists()


def process_video(video_id):
    """Extract metadata, generate thumbnail if missing, and register VideoFile."""
    video = Video.objects.get(pk=video_id)
    video.processing_status = Video.STATUS_PROCESSING
    video.processing_error = ''
    video.save(update_fields=['processing_status', 'processing_error', 'updated_at'])

    try:
        video_path = Path(video.video_file.path)
        meta = probe_media(video_path)
        video.duration = meta['duration']

        if not video.thumbnail:
            thumb_ts = min(3, max(0, video.duration // 4))
            thumb_rel = Path('thumbnails') / f'video_{video.id}.jpg'
            thumb_abs = Path(settings.MEDIA_ROOT) / thumb_rel
            if generate_thumbnail(video_path, thumb_abs, timestamp_seconds=thumb_ts):
                with open(thumb_abs, 'rb') as f:
                    video.thumbnail.save(f'video_{video.id}.jpg', File(f), save=False)

        mime_type, _ = mimetypes.guess_type(str(video_path))
        VideoFile.objects.update_or_create(
            video=video,
            rendition=VideoFile.RENDITION_ORIGINAL,
            defaults={
                'file': video.video_file.name,
                'mime_type': mime_type or 'video/mp4',
                'file_size': video_path.stat().st_size if video_path.exists() else 0,
                'width': meta['width'],
                'height': meta['height'],
            },
        )

        video.processing_status = Video.STATUS_READY
        video.save(update_fields=['duration', 'thumbnail', 'processing_status', 'updated_at'])
    except Exception as exc:
        video.processing_status = Video.STATUS_FAILED
        video.processing_error = str(exc)[:1000]
        video.save(update_fields=['processing_status', 'processing_error', 'updated_at'])
        raise
