# YakHack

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
    <a href="https://ponywurst.com" target="_blank">
    </a>
    <a href="https://github.com/m-bain/whisperX" target="_blank">
        <img src="https://img.shields.io/badge/WhisperX-FF6F00?style=flat-square&logo=openai&logoColor=white" alt="WhisperX">
    </a>
    <a href="https://ollama.com" target="_blank">
        <img src="https://img.shields.io/badge/Ollama-FFFFFF?style=flat-square&logo=ollama&logoColor=black" alt="Ollama">
    </a>
    <a href="https://huggingface.co/pyannote/speaker-diarization-3.1" target="_blank">
        <img src="https://img.shields.io/badge/Pyannote-Diarization-6BA539?style=flat-square&logo=python&logoColor=white" alt="Pyannote">
    </a>
    <a href="https://ffmpeg.org" target="_blank">
        <img src="https://img.shields.io/badge/FFmpeg-007808?style=flat-square&logo=ffmpeg&logoColor=white" alt="FFmpeg">
    </a>
    <a href="https://developer.nvidia.com/cuda-toolkit" target="_blank">
        <img src="https://img.shields.io/badge/CUDA-76B900?style=flat-square&logo=nvidia&logoColor=white" alt="CUDA">
    </a>
    <a href="https://www.python.org" target="_blank">
        <img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
    </a>
    <a href="https://huggingface.co" target="_blank">
        <img src="https://img.shields.io/badge/HuggingFace-F8D521?style=flat-square&logo=huggingface&logoColor=black" alt="HuggingFace">
    </a>
    <a href="https://opensearch.org" target="_blank">
        <img src="https://img.shields.io/badge/OpenSearch-005EB8?style=flat-square&logo=opensearch&logoColor=white" alt="OpenSearch">
    </a>
    <a href="https://opensearch.org/docs/latest/dashboards/" target="_blank">
        <img src="https://img.shields.io/badge/OpenSearch_Dashboards-005EB8?style=flat-square&logo=opensearch&logoColor=white" alt="OpenSearch Dashboards">
    </a>
    <a href="https://www.chartjs.org" target="_blank">
        <img src="https://img.shields.io/badge/Chart.js-FF6384?style=flat-square&logo=chartdotjs&logoColor=white" alt="Chart.js">
    </a>
    <a href="https://github.com/seaweedfs/seaweedfs" target="_blank">
        <img src="https://img.shields.io/badge/SeaweedFS-00C853?style=flat-square&logo=files&logoColor=white" alt="SeaweedFS">
    </a>
  </p>
</div>

---

## 🎙️ YakHack: Cut Through the Podcast Noise with AI

Tired of scrubbing through hours of podcast rambling to find the good parts? YakHack is your AI-powered sidekick that:

- ✅ Transcribes episodes with speaker detection
- ✅ Summarizes key takeaways in seconds
- ✅ Organizes insights with smart metadata
- ✅ Stores data in OpenSearch for powerful analytics
- ✅ Provides interactive web UI for exploration

Built for researchers, podcast producers, and curious minds, it turns audio yapping into structured knowledge—whether you're analyzing political debates, researching trends, or just saving time on your favorite shows.

### Why It Matters

Podcasts are exploding (over 5 million shows exist!), but finding specific insights is like searching for a needle in a haystack. YakHack automates the tedious work so you can:

- Study content at scale (e.g., track themes across episodes)
- Clip shareable highlights effortlessly
- Archive knowledge searchably
- Analyze trends across episodes with interactive dashboards

Powered by WhisperX, Ollama, pyannote, OpenSearch, and SeaweedFS, it's designed to handle everything from solo rants to multi-speaker roundtables with enterprise-grade storage and search capabilities.

### 🤔 What does YakHack mean?

The name YakHack is a playful mashup of:

- **"Yak"** → From yapping (endless chatter)
- **"Hack"** → Hacking through the noise with AI

It embodies our mission: cutting through podcast verbosity to deliver the signal in the noise. Think of it like a machete for audio jungles—turning hours of unstructured yapping into searchable, scannable insights.

## 🚀 Features

- **AI-Powered Transcription**: Convert podcast audio to text using WhisperX
- **Speaker Diarization**: Identify and separate different speakers in conversations
- **Smart Summarization**: Generate concise episode summaries using Mistral via Ollama
- **Metadata Extraction**: Automatically extract podcast and episode metadata
- **Hardware Optimization**: Automatically detects and optimizes for available hardware (CPU/GPU)
- **OpenSearch Integration**: Store and query processed content with vector search capabilities
- **SeaweedFS Storage**: Distributed file storage for audio files and media assets
- **Interactive Web UI**: Explore podcasts, episodes, and analytics through a modern interface
- **Audio Playback**: Stream episode audio directly from the web interface
- **File Management**: Upload, delete, and manage audio files through the dashboard
- **Theming Support**: Light and dark mode themes for optimal viewing experience
- **Internationalization**: Multi-language support with German and English localization

## 📊 Web Interface

YakHack now includes a comprehensive web interface with three main views, featuring theming support and internationalization:

**🎨 Interface Features:**

- **Theming**: Toggle between light and dark modes
- **Languages**: German and English interface localization
- **Responsive Design**: Optimized for desktop and mobile devices
- **Podcast Management**: Create and configure new podcasts directly through the UI
- **File Management**: Upload audio files manually through drag-and-drop interface
- **Audio Playback**: Stream episodes directly in the browser with integrated player
- **File Operations**: Delete episodes and manage storage through the dashboard

### 1. Podcast Overview

- Browse all available podcasts with banners and descriptions
- Quick access to episode collections
- Upload new episodes via drag-and-drop interface

### 2. Episode Management

**Table View:**

- Free-text search across episodes
- Filter dropdowns for:
  - Topics
  - Genres
  - Public Figures

**Analytics Charts:**

- Genre Distribution
- Topic Popularity over time
- Public Figure Mentions
- Speaker Word Contributions
- Average Sentence Duration
- Speaking Rate (Words Per Minute)
- Word Counts per Episode
- Content Frequency Analysis

### 3. Episode Detail View

Three comprehensive tabs:

**Summary Tab:**

- Episode title and metadata
- Publication date
- Genre classification
- Artists/speakers
- Duration information

**Transcription Tab:**

- Speaker avatars with timestamps
- Interactive transcript with audio playback
- Stream audio directly from SeaweedFS storage
- Speaker-assigned dialogue with seek functionality

**Charts Tab:**

- Top Words analysis
- Average Duration metrics
- Word frequency visualizations

## 📦 Prerequisites

Before using YakHack, ensure you have:

- NVIDIA GPU with CUDA support (recommended) or CPU
- [CUDA Toolkit](https://developer.nvidia.com/cuda-downloads) installed (for GPU acceleration)
- [Ollama](https://ollama.com) installed and running
- [OpenSearch](https://opensearch.org) cluster running
- [SeaweedFS](https://github.com/seaweedfs/seaweedfs) cluster for file storage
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

   Then edit .env with your Hugging Face token, OpenSearch configuration, and other settings.

4. Start OpenSearch and SeaweedFS (if running locally):
   ```bash
   docker-compose up opensearch opensearch-dashboards seaweedfs
   ```

## 🎬 Usage

### Option 1: Manual File Upload (Recommended)

1. Access the web interface at `http://localhost:3000`
2. Navigate to your desired podcast or create a new one
3. Use the drag-and-drop interface to upload MP3 files
4. Files are automatically processed and stored in SeaweedFS
5. View results immediately in the dashboard

### Option 2: Directory Processing (Legacy)

1. Place your podcast MP3 files in the `input/` directory
2. Run the processing script:

   ```bash
   python main.py
   ```

3. Access the web interface at `http://localhost:3000` to explore your processed content
4. Data is automatically indexed in OpenSearch and files stored in SeaweedFS

### Code Workflow (Updated)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#FFD1DC', 'edgeLabelBackground':'#FFF'}}}%%
flowchart TD
    A([Start]) --> B[Load MP3 File]
    B --> C[Check Ollama Status]
    C -->|Ollama Running| D[Create Output Directories]
    C -->|Ollama Not Running| E[Exit with Error]
    D --> F[Convert MP3 to WAV]
    F --> G[Detect Hardware]
    G --> H{Speaker Diarization?}

    H -->|Yes| I[Transcribe with WhisperX]
    I --> J[Run Pyannote Diarization]
    J --> K[Assign Speakers to Segments]

    H -->|No| L[Fast Transcribe\nNo Speaker ID]

    K & L --> M[Extract Metadata\nID3 + Podcast.json]
    M --> N[Find Podcast Entry]
    N --> O[Generate Summary with Ollama]
    O --> P[Build Final JSON Structure]
    P --> Q[Store Audio in SeaweedFS]
    Q --> R[Index Metadata to OpenSearch]
    R --> S([End])

    %% Sub-processes
    subgraph Transcription
        I -->|Original| I1[Load WhisperX Model]
        I1 --> I2[Transcribe Audio]
        I2 --> I3[Align Segments]
    end

    subgraph Diarization
        J --> J1[Initialize Pipeline]
        J1 --> J2[Detect Speakers]
        J2 --> J3[Map to Words]
    end

    subgraph Summarization
        O --> O1[Build Prompt]
        O1 --> O2[Query LLM]
        O2 --> O3[Format Summary]
    end

    subgraph Storage
        Q --> Q1[Upload to SeaweedFS]
        Q1 --> Q2[Connect to OpenSearch]
        Q2 --> Q3[Create Index if Missing]
        Q3 --> Q4[Store Episode Metadata]
        R --> R1[Link Audio File Reference]
    end

    style C fill:#FFA07A,stroke:#333
    style F fill:#A2D9FF,stroke:#333
    style O fill:#BA55D3,stroke:#333
    style Q fill:#90EE90,stroke:#333
    style R fill:#90EE90,stroke:#333
```

## 📊 Web Interface

### 🎨 Interface Features:

- Theming: Toggle between light and dark modes
- Languages: German and English interface localization
- Responsive Design: Optimized for desktop and mobile devices
- Podcast Management: Create and configure new podcasts directly through the UI

YakHack now includes a comprehensive web interface with three main views:

### 1. Podcast Overview

- Browse all available podcasts with banners and descriptions
- Quick access to episode collections
  ![Overview](./_docu/images/home.png)
- Create a new Podcast Entry
  ![Create](./_docu/images/create-podcast.png)

### 2. Episode Management

**Analytics Charts:**

- Genre Distribution
- Topic Popularity over time
- Public Figure Mentions
- Speaker Word Contributions
- Average Sentence Duration
- Speaking Rate (Words Per Minute)
- Word Counts per Episode
- Content Frequency Analysis

![Charts](./_docu/images/podcast-chart.png)

**Table View:**

- Free-text search across episodes
- Filter dropdowns for:
  - Topics
  - Genres
  - Public Figures

![Table](./_docu/images/podcast-table.png)

**Delete Item:**

![Delete](./_docu/images/episode-delete.png)

### 3. Episode Detail View

Five comprehensive tabs:

**Audio Player Tab**

- Episode summary
- Duration
- Audio Player for the whole Episode

![Audio Player](./_docu/images/podcast-flyout-audio-player.png)

**Summary Tab:**

- Episode title and metadata
- Publication date
- Genre classification
- Artists/speakers
- Duration information

![Summary](./_docu/images/podcast-flyout-summary.png)

**Transcription Tab:**

- Speaker avatars with timestamps
- Interactive transcript playback
- Speaker-assigned dialogue
- Audio Player for the whole Episode
- Audio Player Jumper for the Episodes

![Transcription](./_docu/images/podcast-flyout-transcript.png)

**Charts Tab:**

- Top Words analysis
- Average Duration metrics
- Word frequency visualizations

![Chart](./_docu/images/podcast-flyout-chart.png)

**Plain Tab**

- Show the Raw Episode

![Plain](./_docu/images/podcast-flyout-plain.png)

### 4. Darkmode

![Dark](./_docu/images/theme-dark.png)

### 5. Translation

![ENG](./_docu/images/language-en.png)

## 📊 Data Storage

YakHack uses a hybrid storage architecture:

### SeaweedFS - File Storage

- **Audio Files**: Original MP3s and converted WAV files
- **Media Assets**: Podcast banners, speaker avatars, and other images
- **Distributed Storage**: Scalable file storage across multiple nodes
- **Direct Streaming**: Audio playback directly from storage without download

### OpenSearch - Metadata & Search

- **Episode Metadata**: Transcripts, summaries, and technical data
- **Vector Search**: Semantic search across episode content
- **Real-time Analytics**: Live dashboards and metrics
- **Cross-Episode Analysis**: Compare themes, topics, and speakers across shows

This architecture enables:

- **Fast Audio Streaming**: Direct playback from SeaweedFS
- **Powerful Search**: Full-text and semantic search via OpenSearch
- **Scalability**: Handle thousands of episodes and terabytes of audio
- **Reliability**: Distributed storage with redundancy

## 🔧 Manual Podcast Definition

The `podcast/podcast.json` file contains metadata about all podcasts you want to process. Here's how to configure it:

#### Example Configuration

```json
[
  {
    "podcast_name": "LANZ & PRECHT",
    "description": "In dem ZDF-Podcast sprechen Markus Lanz Journalist, Talkshow-Moderator und Richard David Precht Philosoph, Schriftsteller über die gesellschaftlich und politisch relevanten Themen unserer Zeit.",
    "language": "de",
    "banner": "https://example.com/banner.jpg",
    "default_speakers": [
      {
        "name": "Markus Lanz",
        "description": "Markus Lanz ist ein deutscher Journalist, Fernsehmoderator und Produzent.",
        "avatar": "https://example.com/markus-lanz.jpg",
        "voice_sample_segment": {
          "file": "207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.wav",
          "start": 23,
          "end": 43
        }
      },
      {
        "name": "Richard David Precht",
        "description": "Richard David Precht ist ein deutscher Philosoph, Publizist und Autor zahlreicher Bestseller.",
        "avatar": "https://example.com/richard-precht.jpg",
        "voice_sample_segment": {
          "file": "207146-ausgabe-196-verlustangst-populisten-sind-gute-verlustunternehmer.wav",
          "start": 44,
          "end": 74
        }
      }
    ]
  }
]
```

## 🏗️ Local Development

For local development, you need to set up the OpenSearch stack:

### SeaweedFS Setup

1. Install and start SeaweedFS:

   ```bash
   # Download SeaweedFS
   wget https://github.com/seaweedfs/seaweedfs/releases/download/3.xx/linux_amd64.tar.gz
   tar -xzf linux_amd64.tar.gz

   # Start master server
   ./weed master

   # Start volume server (in another terminal)
   ./weed volume -dir="./data" -max=100

   # Start filer (in another terminal)
   ./weed filer
   ```

### OpenSearch Setup

1. Pull and setup OpenSearch Dashboards:

   ```bash
   git clone https://github.com/opensearch-project/OpenSearch-Dashboards.git
   cd OpenSearch-Dashboards
   git checkout 2.19.2
   ```

2. Install Security Dashboard Plugin:

   ```bash
   git clone https://github.com/opensearch-project/security-dashboards-plugin.git
   cd security-dashboards-plugin
   git checkout 2.19.2.0
   ```

3. Start the development stack:
   ```bash
   docker-compose up -d
   ```

### Type Definitions

TypeScript interfaces for the YakHack data structure:

| Interface            | Description                                                    |
| -------------------- | -------------------------------------------------------------- |
| `HardwareConfig`     | Hardware detection settings (device, batch size, compute type) |
| `EpisodeSummary`     | AI-generated episode summary container                         |
| `SpeakerSummary`     | Speaker identification and summary data                        |
| `Categorize`         | Episode classification (genre, topics, public figures)         |
| `WordSegment`        | Individual word with timing and speaker assignment             |
| `Segment`            | Text segment with speaker, timing, and word details            |
| `Content`            | Complete transcript with segments and word-level data          |
| `Metadata`           | Episode technical metadata (title, duration, audio specs)      |
| `VoiceSampleSegment` | Audio sample reference for speaker identification              |
| `Speaker`            | Speaker profile with avatar and voice sample                   |
| `PodcastEntry`       | Podcast metadata with default speakers and branding            |
| `PodcastEpisode`     | Complete episode data structure for OpenSearch storage         |

## 🗺️ Roadmap

**Legend**

| Symbol | Meaning               |
| ------ | --------------------- |
| +      | New feature           |
| !      | Infrastructure change |
| #      | UI/Visualization      |

### ✅ v1.3.0 (SeaweedFS & Enhanced UI) - COMPLETED

**🎯 Goal:** Distributed file storage and improved user experience

```diff
✅ SeaweedFS Integration:
  - Distributed file storage for audio files
  - Direct audio streaming in web interface
  - Scalable media asset management
✅ Enhanced UI Features:
  - Manual file upload via drag-and-drop
  - Audio playbook integrated in transcription view
  - File deletion and management capabilities
  - Improved file handling workflows
```

### v1.4.0 (Guest Speaker Detection & Advanced Analytics)

**🎯 Goal:** Automatically identify irregular participants

```diff
+ Voiceprint Analysis:
  - Compare against known speaker profiles
  - Flag potential new guests
+ Confidence Scoring:
  - Rate similarity to default speakers
+ Metadata Enrichment:
  - Auto-tag "Guest" segments in transcripts
+ Advanced Analytics:
  - Speaker similarity clustering
  - Voice pattern recognition
```

### v1.5.0 (Cross-Podcast Citation Tracking)

**🎯 Goal:** Map reference networks across shows

```diff
+ Entity Resolution:
  - Link mentioned people/orgs to knowledge base
+ Citation Graphs:
  - Visualize "who cites whom" relationships
+ Contextual Analysis:
  - Detect supportive/contrasting references
+ Advanced Search:
  - Semantic search across all content
  - Citation network exploration
```

### v1.6.0 (Advanced Analytics & ML)

**🎯 Goal:** Deep content insights and predictive analytics

```diff
+ Sentiment Analysis:
  - Track emotional tone across episodes
  - Speaker sentiment profiles
+ Topic Modeling:
  - Automatic topic discovery
  - Topic evolution tracking
+ Predictive Features:
  - Content recommendation engine
  - Trending topic detection
```

## 🙏 Acknowledgments

- WhisperX for speech recognition
- Ollama for AI summarization
- Pyannote for speaker diarization
- OpenSearch for data storage and search
- Chart.js for data visualization
