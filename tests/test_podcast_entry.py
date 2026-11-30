"""podcast_entry_from_dict: yakhack-podcasts documents into PodcastEntry (fixes load_podcasts returning [])."""
import pytest

from runner.models import PodcastEntry, Speaker, VoiceSampleSegment, podcast_entry_from_dict


def test_builds_entry_with_speakers_and_voice_samples():
    entry = podcast_entry_from_dict({
        "id": "abc",
        "podcast_name": " Brandt & Weber ",
        "description": "Gespräche",
        "language": "de",
        "banner": "banner.png",
        "default_speakers": [
            {"name": "Lena Brandt", "description": "Host", "avatar": "a.png",
             "voice_sample_segment": {"file": "brandt.mp3", "start": "12", "end": 30.7}},
            {"name": "Tom Weber"},
        ],
    })

    assert entry == PodcastEntry(
        podcast_name="Brandt & Weber",
        description="Gespräche",
        language="de",
        banner="banner.png",
        default_speakers=[
            Speaker(name="Lena Brandt", description="Host", avatar="a.png",
                    voice_sample_segment=VoiceSampleSegment(file="brandt.mp3", start=12, end=30)),
            Speaker(name="Tom Weber"),
        ],
    )


def test_speakers_without_name_and_bad_samples_are_dropped_not_fatal():
    entry = podcast_entry_from_dict({
        "podcast_name": "P",
        "default_speakers": [{"name": ""}, "junk", {"name": "A", "voice_sample_segment": {"file": "a.mp3", "start": "x"}}],
    })

    assert [s.name for s in entry.default_speakers] == ["A"]
    assert entry.default_speakers[0].voice_sample_segment is None
    assert entry.language == "de"


def test_document_without_name_is_rejected():
    with pytest.raises(ValueError):
        podcast_entry_from_dict({"language": "en"})
