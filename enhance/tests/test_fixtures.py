from tests.conftest import needs_ffmpeg


@needs_ffmpeg
def test_synthetic_media_exist_and_are_not_empty(video_progressive, video_interlaced,
                                                 video_no_audio, video_rotated, image_png):
    for path in (video_progressive, video_interlaced, video_no_audio, video_rotated, image_png):
        assert path.exists() and path.stat().st_size > 0
