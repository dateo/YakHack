<br />
<div align="center">
  <a href="https://github.com/noahzmr/YakHack">
    <img src="https://avatars.githubusercontent.com/u/65290559?v=4" alt="Logo" width="320">
  </a>

  <h3 align="center">YakHack</h3>
    <br />
    <a href="https://github.com/noahzmr/YakHack/issues/new" target="_blank"><strong>Report error »</strong></a>
  <p align="center">
    Hacking through podcast yapping with AI.
    <br />
    <br />
    <a href="https://ponywurst.com" target="_blank">ponywurst Homepage</a>
    ·
    <a href="https://huggingface.co" target="_blank">Hugging Face</a>
    ·
    <a href="www.google.com/url?sa=t&rct=j&q=&esrc=s&source=web&cd=&ved=2ahUKEwih1YqN_fCNAxX7RvEDHZQ5MgwQFnoECBsQAQ&url=https%3A%2F%2Fgithub.com%2Fm-bain%2FwhisperX&usg=AOvVaw1xjQGJnI4aWyRCYpSWH_l1&opi=89978449" target="_blank">WhisperX</a>
    ·
    <a href="https://ollama.com" target="_blank">Ollama</a>
  </p>
</div>

## 🚀 Features

- **AI-Powered Transcription**: Convert podcast audio to text using WhisperX
- **Speaker Diarization**: Identify and separate different speakers in conversations
- **Smart Summarization**: Generate concise episode summaries using Mistral via Ollama
- **Metadata Extraction**: Automatically extract podcast and episode metadata
- **Hardware Optimization**: Automatically detects and optimizes for available hardware (CPU/GPU)

## 📦 Prerequisites

Before using YakHack, ensure you have:

- NVIDIA GPU with CUDA support (recommended) or CPU
- [CUDA Toolkit](https://developer.nvidia.com/cuda-downloads) installed (for GPU acceleration)
- [Ollama](https://ollama.com) installed and running
- Hugging Face account with access to [pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1)

## 🛠️ Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/noahzmr/YakHack.git
   cd YakHack
   ```

2. Install Python dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Set up environment variables:
   ```bash
   cp .env.example .env
   ```
   Then edit .env with your Hugging Face token and other configurations.

## 🎬 Usage

1. Place your podcast MP3 files in the `input/` directory
2. Run the processing script:

   ```bash
   python main.py
   ```

3. Find processed results in the `output/` directory, including:
   - [Raw transcripts](https://github.com/noahzmr/YakHack/blob/main/output/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer/raw_transcript.json)
   - [Speaker-assigned transcripts](https://github.com/noahzmr/YakHack/blob/main/output/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer/transcript.json)
   - [One Object with all needed information's](https://github.com/noahzmr/YakHack/blob/main/output/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer/final.json)
     - Including AI-generated summaries

Example Terminal Output:

```bash
🔍 [START] Checking Ollama server using the ollama Python module...
🌐 [STEP] Querying available models via ollama.list() ...
📦 [STEP] Available models found:
   - None
✅ [END] Ollama is ready with available models.
🎧 [START] Processing: input/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.mp3
📁 [PATH] Checking/creating output directory for: input/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.mp3
📁 [PATH] Output directory ready: output/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer
🎵 [START] Converting MP3 to WAV: input/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.mp3
⏭️ [SKIP] WAV already exists: output/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer
🎵 [END] Returning WAV path: output/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer
🔍 [START] Hardware-Erkennung läuft...
✅ [STEP] torch erfolgreich importiert.
🛑 [STEP] Keine CUDA-GPU gefunden, benutze CPU.
🖥️ [END] Nur CPU erkannt: device=cpu, batch_size=4, compute_type=float32
⏭️ [SKIP] Output file already exists: output/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer/transcript.json
🔍 [START] Loading podcast metadata...
🔍 [START] Extracting metadata from: input/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.mp3
🔄 [STEP] Loading MP3 file...
✅ [STEP] MP3 file loaded.
🔖 [STEP] Found 10 tags in MP3 file.
   - [TAG] TDRC: 2025
📅 [STEP] Parsing date tag: 2025
✅ [STEP] Date parsed as: 2025
🔗 [STEP] Collecting audio technical metadata...
   - [TAG] TIT2: AUSGABE 196 (Verlustangst: Populisten sind gute Verlustunternehmer)
   - [TAG] TPE1: (default: '')
   - [TAG] TALB: LANZ & PRECHT
   - [TAG] TCON: Podcast
   - [TAG] COMM::'eng': (default: '')
✅ [STEP] Basic metadata collected.
✅ [END] Metadata extraction complete. Keys: ['title', 'album', 'date', 'genre', 'duration_seconds', 'bitrate_kbps', 'sample_rate_hz', 'channels']
🔍 [START] Searching for podcast entry matching: 'LANZ & PRECHT'
📂 [START] Loading podcasts from: podcast/podcast.json
✅ [END] Loaded 1 podcast entries.
   - [CHECK] Comparing with: 'LANZ & PRECHT'
✅ [FOUND] Match found: LANZ & PRECHT
📄 Generating summary via Ollama...
🎧 [END] Finished processing: input/207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.mp3
```

## 🔧 Configuration

Edit `podcast/podcast.json` to add default information about your podcasts, including:

- Podcast names
- Default speakers
- Descriptions
- Languages
