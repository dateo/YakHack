---
type: Reference
title: "Web interface"
description: "What the earlier YakHack web interface on port 3000 showed: podcasts, episode tables and charts, and an episode view with audio, summary, transcript and charts."
tags: [reference, web, ui]
status: deprecated
timestamp: "2026-12-03T12:00:00Z"
generated: {by: docs-agent/1, at: "2026-12-03T12:00:00Z"}
---

# Web interface

Older versions of the README described a web interface on `http://localhost:3000` that reads
YakHack's results from OpenSearch and the audio from SeaweedFS. **Its code is not in this
repository and is not published.** A new web app is developed on the `dev` branch of this
repository (folder `web/`), served by the API server. This page keeps the description of the
earlier interface; its screenshots (`_docu/images/`) were deleted from the repository and are
not shown.

# What could it do?

- **Theming**: Toggle between light and dark modes
- **Languages**: German and English interface localization
- **Responsive Design**: Optimized for desktop and mobile devices
- **Podcast Management**: Create and configure new podcasts directly through the UI
- **File Management**: Upload audio files manually through drag-and-drop interface
- **Audio Playback**: Stream episodes directly in the browser with integrated player
- **File Operations**: Delete episodes and manage storage through the dashboard

# 1. Podcast Overview

- Browse all available podcasts with banners and descriptions
- Quick access to episode collections
- Create a new Podcast Entry

# 2. Episode Management

**Analytics Charts:**

- Genre Distribution
- Topic Popularity over time
- Public Figure Mentions
- Speaker Word Contributions
- Average Sentence Duration
- Speaking Rate (Words Per Minute)
- Word Counts per Episode
- Content Frequency Analysis

**Table View:**

- Free-text search across episodes
- Filter dropdowns for:
  - Topics
  - Genres
  - Public Figures

**Delete Item:**

# 3. Episode Detail View

Five comprehensive tabs:

**Audio Player Tab**

- Episode summary
- Duration
- Audio Player for the whole Episode

**Summary Tab:**

- Episode title and metadata
- Publication date
- Genre classification
- Artists/speakers
- Duration information

**Transcription Tab:**

- Speaker avatars with timestamps
- Interactive transcript playback
- Speaker-assigned dialogue
- Audio Player for the whole Episode
- Audio Player Jumper for the Episodes

**Charts Tab:**

- Top Words analysis
- Average Duration metrics
- Word frequency visualizations

**Plain Tab**

- Show the Raw Episode

# 4. Dark mode and languages

- A light and a dark theme
- German and English

