import mimetypes
import os
import re

from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404

from .models import Video, VideoFile

RANGE_RE = re.compile(r'bytes=(\d*)-(\d*)')
CHUNK_SIZE = 256 * 1024  # 256 KB


def _file_chunk_iterator(file_path, offset, length, chunk_size=CHUNK_SIZE):
    with open(file_path, 'rb') as f:
        f.seek(offset)
        remaining = length
        while remaining > 0:
            read_size = min(chunk_size, remaining)
            data = f.read(read_size)
            if not data:
                break
            remaining -= len(data)
            yield data


def stream_video(request, video_id):
    """Serve video bytes with HTTP 206 Partial Content byte-range support."""
    video = get_object_or_404(Video, pk=video_id)
    if not video.can_be_viewed_by(request.user):
        return HttpResponse('Forbidden', status=403)

    video_asset = video.files.filter(rendition=VideoFile.RENDITION_ORIGINAL).first()
    file_field = video_asset.file if video_asset else video.video_file
    if not file_field or not os.path.exists(file_field.path):
        raise Http404('Video file not found.')

    file_path = file_field.path
    file_size = os.path.getsize(file_path)
    content_type = (
        video_asset.mime_type
        if video_asset and video_asset.mime_type
        else (mimetypes.guess_type(file_path)[0] or 'video/mp4')
    )

    range_header = request.META.get('HTTP_RANGE', '').strip()
    if not range_header:
        response = FileResponse(open(file_path, 'rb'), content_type=content_type)
        response['Content-Length'] = str(file_size)
        response['Accept-Ranges'] = 'bytes'
        return response

    match = RANGE_RE.match(range_header)
    if not match:
        response = HttpResponse(status=416)
        response['Content-Range'] = f'bytes */{file_size}'
        return response

    start_str, end_str = match.groups()
    if start_str == '' and end_str == '':
        response = HttpResponse(status=416)
        response['Content-Range'] = f'bytes */{file_size}'
        return response

    if start_str == '':
        # Suffix range: bytes=-N
        suffix_len = int(end_str)
        start = max(0, file_size - suffix_len)
        end = file_size - 1
    else:
        start = int(start_str)
        end = int(end_str) if end_str else file_size - 1

    if start >= file_size or end < start:
        response = HttpResponse(status=416)
        response['Content-Range'] = f'bytes */{file_size}'
        return response

    end = min(end, file_size - 1)
    length = end - start + 1

    response = StreamingHttpResponse(
        _file_chunk_iterator(file_path, start, length),
        status=206,
        content_type=content_type,
    )
    response['Content-Range'] = f'bytes {start}-{end}/{file_size}'
    response['Content-Length'] = str(length)
    response['Accept-Ranges'] = 'bytes'
    return response
