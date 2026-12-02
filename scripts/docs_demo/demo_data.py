"""
Made-up demo content for the docs screenshots: podcasts, episodes, summaries and what
the fake language model answers. Every person, podcast and quote here is invented.
"""

from __future__ import annotations

from typing import Any, Dict, List

PODCASTS: List[Dict[str, Any]] = [
    {
        "podcast_name": "Stadtfunk",
        "language": "de",
        "description": "Der Lokalpodcast der Redaktion: was in der Stadt passiert und wer es entscheidet.",
        "speakers": [{"name": "Anna Berger", "description": "Moderation"},
                     {"name": "Jonas Weber", "description": "Redaktion Stadtpolitik"}],
        "teams": ["newsroom"],
    },
    {
        "podcast_name": "Lab Notes",
        "language": "en",
        "description": "Short conversations with researchers about how everyday technology works.",
        "speakers": [{"name": "Sam Carter", "description": "Host"}],
        "teams": ["science"],
    },
]


def _seg(start: float, speaker: str, text: str) -> Dict[str, Any]:
    return {"start": start, "speaker": speaker, "text": text}


EPISODES: List[Dict[str, Any]] = [
    {
        "episode_id": "demo-stadtfunk-12",
        "podcast": "Stadtfunk",
        "title": "Folge 12: Neue Radwege in der Innenstadt",
        "date": "2026-11-18",
        "file": "stadtfunk-12-radwege.mp3",
        "guests": [{"name": "Dr. Lea Hoffmann", "description": "Verkehrsplanerin der Stadt"}],
        "segments": [
            _seg(0, "Anna Berger", "Willkommen beim Stadtfunk. Heute geht es um die neuen Radwege in der Innenstadt, über die gerade alle reden."),
            _seg(14, "Anna Berger", "Bei mir sind Jonas Weber aus der Redaktion und Dr. Lea Hoffmann, Verkehrsplanerin der Stadt."),
            _seg(26, "Dr. Lea Hoffmann", "Wir bauen bis Ende 2027 insgesamt elf Kilometer geschützte Radwege, zuerst auf der Ringstraße und am Marktplatz."),
            _seg(48, "Jonas Weber", "Dafür fallen in der Ringstraße rund 140 Parkplätze weg. Das hat viele Geschäftsleute verärgert."),
            _seg(66, "Dr. Lea Hoffmann", "Das stimmt, aber wir haben gezählt: zwei Drittel der Kundinnen kommen zu Fuß, mit dem Rad oder mit dem Bus."),
            _seg(88, "Anna Berger", "Was kostet das Ganze, und wer bezahlt es?"),
            _seg(95, "Dr. Lea Hoffmann", "Die Kosten liegen bei etwa 6,2 Millionen Euro. Das Land übernimmt 75 Prozent aus dem Förderprogramm für Radverkehr."),
            _seg(118, "Jonas Weber", "Im Stadtrat gab es trotzdem Streit. Die Fraktion der Freien Wähler wollte die Ringstraße erst 2029 umbauen."),
            _seg(140, "Dr. Lea Hoffmann", "Die Förderung gibt es aber nur, wenn wir 2027 fertig sind. Ein späterer Umbau hätte die Stadt den vollen Betrag gekostet."),
            _seg(163, "Anna Berger", "Viele Hörerinnen fragen, ob es während der Bauzeit Umleitungen für Busse gibt."),
            _seg(172, "Dr. Lea Hoffmann", "Ja, die Linien 3 und 7 fahren ab März für etwa vier Monate über die Bahnhofstraße."),
            _seg(190, "Jonas Weber", "Ich habe mit dem Einzelhandelsverband gesprochen. Er fordert Lieferzonen, damit Geschäfte weiter beliefert werden können."),
            _seg(210, "Dr. Lea Hoffmann", "Die Lieferzonen sind eingeplant: sechs Stück, jeweils morgens von sechs bis elf Uhr."),
            _seg(228, "Anna Berger", "Danke euch beiden. In der nächsten Folge geht es um unser Trinkwasser."),
        ],
        "summary": (
            "Die Stadt baut bis Ende 2027 elf Kilometer geschützte Radwege, zuerst auf der Ringstraße und am Marktplatz [3]. "
            "Dafür fallen in der Ringstraße rund 140 Parkplätze weg, was Geschäftsleute verärgert hat [4]. "
            "Verkehrsplanerin Lea Hoffmann hält dagegen, dass zwei Drittel der Kundschaft zu Fuß, mit dem Rad oder mit dem Bus kommen [5]. "
            "Der Umbau kostet etwa 6,2 Millionen Euro, wovon das Land 75 Prozent trägt [7]. "
            "Im Stadtrat wollten die Freien Wähler den Umbau auf 2029 verschieben [8], doch die Förderung gibt es nur bei Fertigstellung 2027 [9]. "
            "Während der Bauzeit fahren die Buslinien 3 und 7 über die Bahnhofstraße [11], und sechs Lieferzonen sollen den Handel versorgen [13]."
        ),
        "categorize": {"genre": "Lokalpolitik", "topics": ["Radverkehr", "Stadtplanung", "Einzelhandel", "Förderprogramme"],
                       "public_persons": []},
    },
    {
        "episode_id": "demo-stadtfunk-13",
        "podcast": "Stadtfunk",
        "title": "Folge 13: Wie sicher ist unser Trinkwasser?",
        "date": "2026-11-25",
        "file": "stadtfunk-13-trinkwasser.mp3",
        "guests": [{"name": "Markus Lang", "description": "Stadtwerke, Bereich Wasser"}],
        "segments": [
            _seg(0, "Anna Berger", "Willkommen zum Stadtfunk. Heute sprechen wir über unser Trinkwasser."),
            _seg(9, "Anna Berger", "Zu Gast ist Markus Lang von den Stadtwerken, zuständig für die Wasserversorgung."),
            _seg(19, "Markus Lang", "Unser Wasser kommt zu achtzig Prozent aus drei Tiefbrunnen im Süden der Stadt, der Rest aus dem Zweckverband."),
            _seg(38, "Anna Berger", "Im Sommer gab es Berichte über zu viel Nitrat. Was war da los?"),
            _seg(47, "Markus Lang", "Ein Brunnen lag kurz bei 42 Milligramm pro Liter. Der Grenzwert ist 50, wir haben trotzdem gemischt, um darunter zu bleiben."),
            _seg(70, "Markus Lang", "Wir prüfen das Wasser jede Woche an zwölf Stellen im Netz, die Ergebnisse stehen auf unserer Webseite."),
            _seg(88, "Anna Berger", "Und die alten Bleileitungen in der Altstadt?"),
            _seg(95, "Markus Lang", "Die letzten 300 Hausanschlüsse mit Blei tauschen wir bis Mitte 2027 aus. Für Eigentümer ist das kostenlos."),
            _seg(117, "Anna Berger", "Was können Hörerinnen und Hörer selbst tun?"),
            _seg(123, "Markus Lang", "Wer länger weg war, sollte das Wasser kurz laufen lassen, bis es kühl kommt. Mehr braucht es nicht."),
            _seg(140, "Anna Berger", "Danke, Markus Lang. Das war der Stadtfunk."),
        ],
        "summary": (
            "Markus Lang von den Stadtwerken erklärt, dass das Trinkwasser zu achtzig Prozent aus drei Tiefbrunnen kommt [3]. "
            "Ein Brunnen lag im Sommer kurz bei 42 Milligramm Nitrat pro Liter, unter dem Grenzwert von 50 [5]. "
            "Das Wasser wird jede Woche an zwölf Stellen geprüft [6]. "
            "Die letzten 300 Bleianschlüsse in der Altstadt werden bis Mitte 2027 kostenlos getauscht [8]."
        ),
        "categorize": {"genre": "Lokales", "topics": ["Trinkwasser", "Stadtwerke", "Gesundheit"], "public_persons": []},
    },
    {
        "episode_id": "demo-labnotes-4",
        "podcast": "Lab Notes",
        "title": "Episode 4: Why batteries age",
        "date": "2026-11-20",
        "file": "lab-notes-4-batteries.mp3",
        "guests": [{"name": "Dr. Priya Nair", "description": "Battery researcher"}],
        "segments": [
            _seg(0, "Sam Carter", "Welcome to Lab Notes. Today: why does my phone battery hold less charge every year?"),
            _seg(10, "Sam Carter", "My guest is Dr. Priya Nair, who studies lithium-ion batteries."),
            _seg(18, "Dr. Priya Nair", "Every charge cycle, a thin layer grows on the anode and traps some of the lithium for good."),
            _seg(36, "Dr. Priya Nair", "Heat speeds that up a lot. A battery kept at 40 degrees ages about twice as fast as one at 25."),
            _seg(55, "Sam Carter", "So is charging to 100 percent bad?"),
            _seg(60, "Dr. Priya Nair", "Sitting at full charge for hours is the problem. Stopping at 80 percent can roughly double the number of cycles."),
            _seg(82, "Sam Carter", "What about fast charging?"),
            _seg(86, "Dr. Priya Nair", "Fast charging adds some heat, but modern phones slow down near full. The effect is smaller than people think."),
            _seg(104, "Sam Carter", "Thanks, Priya. That was Lab Notes."),
        ],
        "summary": (
            "Dr. Priya Nair explains that each charge cycle grows a layer on the anode that traps lithium [3]. "
            "Heat speeds up ageing: at 40 degrees a battery ages about twice as fast as at 25 [4]. "
            "Stopping at 80 percent instead of sitting at full charge can roughly double the cycles [6], "
            "while fast charging matters less than people think [8]."
        ),
        "categorize": {"genre": "Science", "topics": ["Batteries", "Lithium-ion", "Smartphones"], "public_persons": []},
    },
]

# What the fake language model answers in Ask: (words in the question, answer with
# {phrase} placeholders that become the [n] of the passage containing that phrase).
CHAT_ANSWERS = [
    (("radweg", "parkpl", "kosten", "ringstra"),
     "Die Stadt baut bis Ende 2027 elf Kilometer geschützte Radwege {elf Kilometer}. "
     "Dafür fallen in der Ringstraße rund 140 Parkplätze weg {140 Parkplätze}. "
     "Der Umbau kostet etwa 6,2 Millionen Euro, das Land übernimmt 75 Prozent {6,2 Millionen}."),
    (("hörer", "wünsch", "fragebogen", "themen"),
     "Laut Antworten aus dem Fragebogen wünschen sich Hörer Folgen über den Wohnungsmarkt und die Mieten {Wohnungsmarkt}, "
     "über die Stadtbibliothek {Stadtbibliothek} und über die Zukunft des Hallenbads {Hallenbad}."),
    (("nitrat", "wasser", "blei"),
     "Ein Brunnen lag im Sommer kurz bei 42 Milligramm Nitrat pro Liter, der Grenzwert ist 50 {42 Milligramm}. "
     "Die letzten 300 Bleianschlüsse werden bis Mitte 2027 kostenlos getauscht {300 Hausanschlüsse}."),
    (("battery", "batteries", "charge", "charging"),
     "Each charge cycle grows a layer on the anode that traps lithium {thin layer}. "
     "Stopping at 80 percent instead of sitting at full charge can roughly double the cycles {80 percent}."),
]

FOLLOW_UPS = {
    "de": ["Wann beginnen die Bauarbeiten in der Ringstraße?", "Wo liegen die neuen Lieferzonen?",
           "Wie hat der Einzelhandelsverband reagiert?"],
    "en": ["Does fast charging damage the battery?", "How hot is too hot for a phone?",
           "What happens inside the anode?"],
}

QUESTIONNAIRE = {
    "podcast_name": "Stadtfunk",
    "title": "Hörerumfrage Herbst 2026",
    "description": "Was gefällt euch am Stadtfunk, und worüber sollen wir berichten?",
    "questions": [
        {"text": "Wie gefällt dir der Stadtfunk insgesamt?", "kind": "scale", "required": True,
         "low_label": "gar nicht", "high_label": "sehr"},
        {"text": "Welche Themen interessieren dich?", "kind": "multiple", "required": False,
         "options": ["Verkehr", "Wohnen", "Umwelt", "Kultur"]},
        {"text": "Wie hörst du den Podcast meistens?", "kind": "single", "required": False,
         "options": ["Unterwegs", "Zu Hause", "Bei der Arbeit"]},
        {"text": "Worüber sollen wir eine Folge machen?", "kind": "text", "required": False},
    ],
}

# (respondent, values by question number 1-4)
QUESTIONNAIRE_ANSWERS = [
    ("anna.berger", {1: 5, 2: ["Verkehr", "Wohnen"], 3: "Unterwegs",
                     4: "Mehr Folgen über den Wohnungsmarkt und die steigenden Mieten in der Altstadt."}),
    ("jonas.weber", {1: 4, 2: ["Verkehr"], 3: "Zu Hause", 4: "Wie geht es mit dem Hallenbad weiter?"}),
    ("local", {1: 4, 2: ["Umwelt", "Kultur"], 3: "Unterwegs", 4: "Eine Folge über die Stadtbibliothek und ihre Öffnungszeiten."}),
]

ANALYSIS_PROJECT = {
    "title": "Verkehrswende im Lokalpodcast",
    "question": "Welche Argumente für und gegen den Umbau der Innenstadt kommen im Stadtfunk vor?",
    "podcast_name": "Stadtfunk",
}

CODEBOOK = [
    {"name": "Kosten und Förderung", "definition": "Aussagen über Kosten, Finanzierung oder Fördergelder.",
     "anchor_example": "Das Land übernimmt 75 Prozent aus dem Förderprogramm.", "coding_rule": "Nur mit Bezug zum Umbau; allgemeine Haushaltslage nicht."},
    {"name": "Folgen für den Handel", "definition": "Wie sich der Umbau auf Geschäfte und Lieferverkehr auswirkt.",
     "anchor_example": "Dafür fallen rund 140 Parkplätze weg.", "coding_rule": "Parkplätze, Kundschaft, Lieferzonen."},
    {"name": "Politischer Streit", "definition": "Konflikte im Stadtrat oder zwischen Gruppen über das Projekt.",
     "anchor_example": "Die Freien Wähler wollten erst 2029 umbauen.", "coding_rule": "Fraktionen, Abstimmungen, Verschiebungen."},
]
