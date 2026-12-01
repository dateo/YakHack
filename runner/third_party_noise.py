"""
Hide harmless messages from libraries that YakHack uses as intended.
Imported first by the runner package, so it applies before those libraries load.

- pyannote.audio: "torchcodec is not installed correctly". torchcodec (FFmpeg
  4-7) only decodes audio files; YakHack never gives pyannote a file. whisperx
  decodes with the ffmpeg program and passes the samples in memory
  (whisperx/diarize.py, {"waveform": ...}).
- pyannote.audio: "std(): degrees of freedom is <= 0" from statistics pooling
  over a single frame at the end of a short chunk; the embedding is still used.
- webrtcvad (via Resemblyzer): "pkg_resources is deprecated"; setuptools<81 is
  pinned in requirements.in for exactly this import.
- Lightning: "automatically upgraded your loaded checkpoint" for whisperx's
  bundled VAD model, on every load; nothing to do.
"""

import logging
import warnings

warnings.filterwarnings("ignore", message=r"\s*torchcodec is not installed correctly", category=UserWarning)
warnings.filterwarnings("ignore", message=r"std\(\): degrees of freedom is <= 0", category=UserWarning)
warnings.filterwarnings("ignore", message=r"pkg_resources is deprecated as an API", category=UserWarning)
logging.getLogger("lightning.pytorch.utilities.migration").setLevel(logging.WARNING)
logging.getLogger("pytorch_lightning.utilities.migration").setLevel(logging.WARNING)
