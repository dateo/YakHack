"""
Method appendix of an analysis project (#54, slice 2): how the results came about,
for the appendix of a thesis or a report.

Generated from what YakHack recorded, never written by a language model: the
research question and corpus, every codebook version with its categories, every
coding run with model, prompt version and prompt settings, the reviews, the
agreement with people per category, the stability between runs, how reliable the
automatic steps are as far as measured (engines and models actually used, with
YakHack's measured figures from runner/quality.py, or "not measured"), and which
quality targets were met, missed or not measured yet. In English or German (`lang`).
Markdown, so it can be pasted into a thesis or converted with pandoc.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from runner import quality
from runner.agreement import AGREEMENT_TARGET, STABILITY_TARGET

# statement check results, in the words of the UI's badges (web/src/lib/evidence.ts)
STATUSES = ("supported", "unsupported", "contradicted", "quote_failed", "uncited", "unchecked")

T = {
    "en": {
        "title": "Method appendix", "question": "Research question", "corpus": "Corpus", "podcasts": "Projects",
        "episodes": "Selected recordings", "all": "all", "period": "Period", "any": "any", "unit": "Unit of analysis",
        "context": "Context", "context_n": "{n} unit(s) before and after, read but not coded",
        "units": {"segment": "one transcript segment", "turn": "one speaker's turn", "passage": "a passage of about 120 words"},
        "approach": "Approach",
        "approach_text": ("Qualitative content analysis with a category system owned by the researchers (Mayring; Kuckartz). "
                          "A language model applied a frozen codebook version to every unit and proposed new categories; "
                          "people decided on every change to the codebook. A code counted only with words from its unit "
                          "as evidence; codes whose quoted words were not in the unit were discarded automatically."),
        "codebook": "Codebook", "versions": "Versions", "version": "Version", "frozen": "frozen", "by": "by",
        "categories_of": "Categories of version {n}", "name": "Category", "origin": "Origin", "definition": "Definition",
        "rule": "Coding rule", "anchor": "Anchor example", "examples": "Examples / counter-examples from reviews",
        "deductive": "deductive", "inductive": "inductive", "no_version": "No version frozen yet.",
        "prompt": "Prompt settings of version {n}", "guidance_coding": "Guidance for coding",
        "guidance_suggestions": "Guidance for suggestions", "language": "Language of notes", "none": "none",
        "runs": "AI coding runs", "run_cols": "Run | Version | Model | Prompt | Units | Failed | Started | YakHack",
        "no_runs": "No coding run yet.", "temperature": "All runs at temperature {t}.",
        "temperature_mixed": "Temperature per run: {runs}.", "not_recorded": "not recorded",
        "prompt_docs": "The coding prompt and its versions are listed in YakHack's documentation (docs/technical/analysis-projects.md).",
        "review": "Review by people", "review_line": "Run {run}: {reviewed} of {coded} coded units reviewed.",
        "review_cols": "Category | Accepted | Rejected | Added", "no_review": "No codings reviewed yet.",
        "agreement": "Agreement between the AI and people",
        "agreement_text": ("Per category, Cohen's kappa over a random sample of units coded by people without seeing the "
                           "AI's codes (blind), as \"applies / does not apply\". Words after Landis and Koch (1977). "
                           "Target: kappa ≥ {target} per category. In brackets the 95 % interval (percentile bootstrap "
                           "over the units, 2,000 draws); none where too few units carry the category. Krippendorff's alpha "
                           "(nominal) next to it."),
        "sample_line": "Sample of {size} units from run {run} (seed {seed}), coded by {coders}.",
        "kappa_cols": "Category | Compared | n | Kappa [95 % CI] | Alpha | Both / only first / only second / neither",
        "no_agreement": "No sample coded by people yet.",
        "stability": "Stability between runs",
        "stability_text": "Two runs with the same settings (version {version}, {model}, {prompt}): {identical} of the units coded identically. Target: kappa ≥ {target} per category.",
        "no_stability": "Not measured: no two finished runs with the same settings.",
        "reliability": "Reliability of the automatic steps",
        "reliability_text": ("How accurate the automatic steps are, as far as measured. The figures come from YakHack's own "
                             "benchmarks on the material named, not from this project's recordings: they show the order of "
                             "magnitude to expect, not the error in this corpus."),
        "transcription": "Transcription", "transcription_cols": "Engine | Language | Recordings | Word error rate, read speech | Word error rate, spontaneous speech",
        "no_transcripts": "No transcript information recorded for the corpus.",
        "speakers": "Speaker detection: {value} of the words given to the right speaker ({material}). Speaker names are not checked.",
        "statements": "Summary statements", "statements_line": "{n} statements in {recordings} recording(s), checked automatically against their cited passages: {counts}.",
        "no_statements": "No summary statements in the corpus.",
        "judge_cols": "Checking model | Prompt | True statements kept | False statements caught",
        "self_rating": ("Each check also records the checking model's rating of itself (0–1). It is not a calibrated "
                        "probability; YakHack shows it as high (≥ 0.8), medium (≥ 0.6) or low."),
        "status": {"supported": "supported", "unsupported": "probably not supported", "contradicted": "contradicted",
                   "quote_failed": "quote not found", "uncited": "no source", "unchecked": "not checked"},
        "hypotheses": "Hypothesis checks", "hypotheses_line": "{n} check(s) with {models}, prompt {prompts}.",
        "hypotheses_recall": "Whether a check finds all relevant passages (recall) was not measured; a passage it did not find is not evidence against the hypothesis.",
        "no_hypotheses": "No hypothesis check.",
        "limits": "Limits",
        "limit_items": ["Measured on small samples: the checking models on 23 planted false statements; transcription on 10-minute excerpts.",
                        "A model's rating of itself is not a probability and is not used to count anything.",
                        "At temperature 0 a model gives the same answer to the same input on the same server; another server version or model can differ. The stability between runs is measured above."],
        "pct": "{value} ({material})",
        "targets": "Quality targets", "target_cols": "Target | Result", "met": "met", "missed": "missed",
        "not_measured": "not measured", "t_agree": "Agreement with people, kappa ≥ {t} per category",
        "t_stab": "Stability between runs, kappa ≥ {t} per category", "t_evidence": "Every counted code has evidence from its unit",
        "always": "enforced by YakHack", "below": "below the target: {names}", "undefined": "not defined",
        "references": "References",
        "refs": ["Cohen, J. (1960). A coefficient of agreement for nominal scales. Educational and Psychological Measurement, 20(1), 37–46.",
                 "Kuckartz, U. (2018). Qualitative Inhaltsanalyse. Methoden, Praxis, Computerunterstützung (4th ed.). Beltz Juventa.",
                 "Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. Biometrics, 33(1), 159–174.",
                 "Mayring, P. (2015). Qualitative Inhaltsanalyse. Grundlagen und Techniken (12th ed.). Beltz."],
        "generated": "Generated by YakHack {version} on {date} from the project's records.",
    },
    "de": {
        "title": "Methodenanhang", "question": "Forschungsfrage", "corpus": "Korpus", "podcasts": "Projekte",
        "episodes": "Ausgewählte Aufnahmen", "all": "alle", "period": "Zeitraum", "any": "beliebig", "unit": "Analyseeinheit",
        "context": "Kontext", "context_n": "{n} Einheit(en) davor und danach, gelesen, aber nicht kodiert",
        "units": {"segment": "ein Transkriptsegment", "turn": "ein Redebeitrag einer Person", "passage": "eine Passage von etwa 120 Wörtern"},
        "approach": "Vorgehen",
        "approach_text": ("Qualitative Inhaltsanalyse mit einem Kategoriensystem in der Hand der Forschenden (Mayring; Kuckartz). "
                          "Ein Sprachmodell wandte eine eingefrorene Codebuch-Version auf jede Einheit an und schlug neue "
                          "Kategorien vor; über jede Änderung am Codebuch entschieden Menschen. Ein Code zählte nur mit "
                          "Wörtern aus seiner Einheit als Beleg; Codes, deren zitierte Wörter nicht in der Einheit standen, "
                          "wurden automatisch verworfen."),
        "codebook": "Codebuch", "versions": "Versionen", "version": "Version", "frozen": "eingefroren", "by": "von",
        "categories_of": "Kategorien der Version {n}", "name": "Kategorie", "origin": "Herkunft", "definition": "Definition",
        "rule": "Kodierregel", "anchor": "Ankerbeispiel", "examples": "Beispiele / Gegenbeispiele aus Reviews",
        "deductive": "deduktiv", "inductive": "induktiv", "no_version": "Noch keine Version eingefroren.",
        "prompt": "Prompt-Einstellungen der Version {n}", "guidance_coding": "Hinweise zum Kodieren",
        "guidance_suggestions": "Hinweise zu Vorschlägen", "language": "Sprache der Notizen", "none": "keine",
        "runs": "KI-Kodierläufe", "run_cols": "Lauf | Version | Modell | Prompt | Einheiten | Fehlgeschlagen | Gestartet | YakHack",
        "no_runs": "Noch kein Kodierlauf.", "temperature": "Alle Läufe mit Temperatur {t}.",
        "temperature_mixed": "Temperatur je Lauf: {runs}.", "not_recorded": "nicht aufgezeichnet",
        "prompt_docs": "Der Kodier-Prompt und seine Versionen sind in der Dokumentation von YakHack beschrieben (docs/technical/analysis-projects.md).",
        "review": "Prüfung durch Menschen", "review_line": "Lauf {run}: {reviewed} von {coded} kodierten Einheiten geprüft.",
        "review_cols": "Kategorie | Bestätigt | Verworfen | Ergänzt", "no_review": "Noch keine Kodierungen geprüft.",
        "agreement": "Übereinstimmung zwischen KI und Menschen",
        "agreement_text": ("Je Kategorie Cohens Kappa über eine Zufallsstichprobe von Einheiten, die Menschen ohne Kenntnis der "
                           "KI-Codes (blind) kodierten, als \"trifft zu / trifft nicht zu\". Bezeichnungen nach Landis und Koch "
                           "(1977). Ziel: Kappa ≥ {target} je Kategorie. In Klammern das 95-%-Intervall (Perzentil-Bootstrap "
                           "über die Einheiten, 2.000 Ziehungen); keines, wo zu wenige Einheiten die Kategorie tragen. "
                           "Daneben Krippendorffs Alpha (nominal)."),
        "sample_line": "Stichprobe von {size} Einheiten aus Lauf {run} (Seed {seed}), kodiert von {coders}.",
        "kappa_cols": "Kategorie | Verglichen | n | Kappa [95-%-KI] | Alpha | Beide / nur erste / nur zweite / keine",
        "no_agreement": "Noch keine von Menschen kodierte Stichprobe.",
        "stability": "Stabilität zwischen Läufen",
        "stability_text": "Zwei Läufe mit gleichen Einstellungen (Version {version}, {model}, {prompt}): {identical} der Einheiten gleich kodiert. Ziel: Kappa ≥ {target} je Kategorie.",
        "no_stability": "Nicht gemessen: keine zwei abgeschlossenen Läufe mit gleichen Einstellungen.",
        "reliability": "Zuverlässigkeit der automatischen Schritte",
        "reliability_text": ("Wie genau die automatischen Schritte sind, soweit gemessen. Die Werte stammen aus YakHacks eigenen "
                             "Messungen am genannten Material, nicht aus den Aufnahmen dieses Projekts: Sie zeigen die "
                             "Größenordnung, nicht den Fehler in diesem Korpus."),
        "transcription": "Transkription", "transcription_cols": "Engine | Sprache | Aufnahmen | Wortfehlerrate, gelesene Sprache | Wortfehlerrate, spontane Sprache",
        "no_transcripts": "Für das Korpus sind keine Angaben zur Transkription aufgezeichnet.",
        "speakers": "Sprechererkennung: {value} der Wörter der richtigen Person zugeordnet ({material}). Namen der Sprechenden werden nicht geprüft.",
        "statements": "Aussagen der Zusammenfassungen", "statements_line": "{n} Aussagen in {recordings} Aufnahme(n), automatisch an ihren zitierten Passagen geprüft: {counts}.",
        "no_statements": "Keine Aussagen von Zusammenfassungen im Korpus.",
        "judge_cols": "Prüfmodell | Prompt | Wahre Aussagen bestätigt | Falsche Aussagen erkannt",
        "self_rating": ("Jede Prüfung zeichnet auch die Selbsteinschätzung des Prüfmodells auf (0–1). Sie ist keine "
                        "kalibrierte Wahrscheinlichkeit; YakHack zeigt sie als hoch (≥ 0,8), mittel (≥ 0,6) oder niedrig."),
        "status": {"supported": "belegt", "unsupported": "wahrscheinlich nicht belegt", "contradicted": "widersprochen",
                   "quote_failed": "Zitat nicht gefunden", "uncited": "ohne Quelle", "unchecked": "nicht geprüft"},
        "hypotheses": "Hypothesenprüfungen", "hypotheses_line": "{n} Prüfung(en) mit {models}, Prompt {prompts}.",
        "hypotheses_recall": "Ob eine Prüfung alle relevanten Passagen findet (Recall), wurde nicht gemessen; eine nicht gefundene Passage ist kein Beleg gegen die Hypothese.",
        "no_hypotheses": "Keine Hypothesenprüfung.",
        "limits": "Grenzen",
        "limit_items": ["Gemessen an kleinen Stichproben: die Prüfmodelle an 23 eingeschleusten falschen Aussagen, die Transkription an 10-Minuten-Ausschnitten.",
                        "Die Selbsteinschätzung eines Modells ist keine Wahrscheinlichkeit und geht in keine Zählung ein.",
                        "Bei Temperatur 0 gibt ein Modell auf demselben Server für dieselbe Eingabe dieselbe Antwort; eine andere Server-Version oder ein anderes Modell kann abweichen. Die Stabilität zwischen Läufen ist oben gemessen."],
        "pct": "{value} ({material})",
        "targets": "Qualitätsziele", "target_cols": "Ziel | Ergebnis", "met": "erreicht", "missed": "verfehlt",
        "not_measured": "nicht gemessen", "t_agree": "Übereinstimmung mit Menschen, Kappa ≥ {t} je Kategorie",
        "t_stab": "Stabilität zwischen Läufen, Kappa ≥ {t} je Kategorie", "t_evidence": "Jeder gezählte Code hat einen Beleg aus seiner Einheit",
        "always": "von YakHack erzwungen", "below": "unter dem Ziel: {names}", "undefined": "nicht definiert",
        "references": "Literatur",
        "refs": ["Cohen, J. (1960). A coefficient of agreement for nominal scales. Educational and Psychological Measurement, 20(1), 37–46.",
                 "Kuckartz, U. (2018). Qualitative Inhaltsanalyse. Methoden, Praxis, Computerunterstützung (4. Aufl.). Beltz Juventa.",
                 "Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. Biometrics, 33(1), 159–174.",
                 "Mayring, P. (2015). Qualitative Inhaltsanalyse. Grundlagen und Techniken (12. Aufl.). Beltz."],
        "generated": "Erzeugt von YakHack {version} am {date} aus den Aufzeichnungen des Projekts.",
    },
}


def _cell(text: Any) -> str:
    return " ".join(str(text if text is not None else "").split()).replace("|", "\\|")


def _kappa(value: Optional[float], t: Dict[str, Any], row: Optional[Dict[str, Any]] = None) -> str:
    """Kappa with its 95 % interval when the row has one: "0.55 [0.21, 0.83]"."""
    if value is None:
        return t["undefined"]
    low, high = (row or {}).get("kappa_low"), (row or {}).get("kappa_high")
    return f"{value:.2f}" + (f" [{low:.2f}, {high:.2f}]" if low is not None and high is not None else "")


def method_appendix(project: Dict[str, Any], runs: Sequence[Dict[str, Any]], reviews: Dict[str, Dict[str, Any]],
                    agreements: Sequence[Dict[str, Any]], stability: Optional[Dict[str, Any]], *, lang: str = "en",
                    yakhack_version: str = "", today: str = "", reliability: Optional[Dict[str, Any]] = None) -> str:
    """
    reviews: run id -> review summary (runner/review.summary); agreements: per coded
    sample {sample, result} (runner/agreement.agreement + flag_low); stability: a
    run comparison (runner/agreement.compare_runs) of two runs with the same settings;
    reliability: what the corpus' recordings and checks used (reliability_facts).
    """
    t = T.get(lang, T["en"])
    corpus = project.get("corpus") or {}
    out: List[str] = [f"# {t['title']}: {project.get('title')}", ""]

    out += [f"## {t['question']}", "", str(project.get("research_question") or ""), ""]
    period = (f"{corpus.get('from') or '…'} – {corpus.get('to') or '…'}" if corpus.get("from") or corpus.get("to")
              else t["any"])
    out += [f"## {t['corpus']}", "",
            f"- {t['podcasts']}: {', '.join(corpus.get('podcasts') or [])}",
            f"- {t['episodes']}: {', '.join(corpus.get('episode_ids') or []) or t['all']}",
            f"- {t['period']}: {period}",
            f"- {t['unit']}: {t['units'].get(project.get('unit'), project.get('unit'))}",
            f"- {t['context']}: {t['context_n'].format(n=project.get('context_unit', 1))}", ""]
    out += [f"## {t['approach']}", "", t["approach_text"], ""]

    versions = project.get("versions") or []
    out += [f"## {t['codebook']}", ""]
    if not versions:
        out += [t["no_version"], ""]
    else:
        out += [f"### {t['versions']}", ""]
        for v in versions:
            note = f": {v['note']}" if v.get("note") else ""
            out.append(f"- {t['version']} {v['version']}, {t['frozen']} {str(v.get('frozen_at'))[:10]} {t['by']} "
                       f"{v.get('frozen_by')}, {len(v.get('categories') or [])} {t['name'].lower()}{'' if lang == 'de' else '(s)'}{note}")
        latest = versions[-1]
        out += ["", f"### {t['categories_of'].format(n=latest['version'])}", "",
                f"| {t['name']} | {t['origin']} | {t['definition']} | {t['rule']} | {t['anchor']} | {t['examples']} |",
                "|---|---|---|---|---|---|"]
        for c in latest.get("categories") or []:
            out.append(f"| {_cell(c.get('name'))} | {t.get(c.get('origin'), c.get('origin'))} | {_cell(c.get('definition'))} | "
                       f"{_cell(c.get('coding_rule'))} | {_cell(c.get('anchor_example'))} | "
                       f"{len(c.get('examples') or [])} / {len(c.get('counter_examples') or [])} |")
        prompt = latest.get("prompt") or {}
        out += ["", f"### {t['prompt'].format(n=latest['version'])}", "",
                f"- {t['guidance_coding']}: {_cell(prompt.get('coding_guidance')) or t['none']}",
                f"- {t['guidance_suggestions']}: {_cell(prompt.get('suggestion_guidance')) or t['none']}",
                f"- {t['language']}: {_cell(prompt.get('language')) or t['none']}", ""]

    out += [f"## {t['runs']}", ""]
    done = [r for r in runs if r.get("status") == "done"]
    if not runs:
        out += [t["no_runs"], ""]
    else:
        out += [f"| {t['run_cols']} |", "|" + "---|" * len(t["run_cols"].split("|"))]
        for r in sorted(runs, key=lambda r: r.get("created_at") or ""):
            out.append(f"| {r['run_id']} ({r.get('status')}) | {r.get('version')} | {_cell(r.get('model'))} | "
                       f"{_cell(r.get('prompt_version'))} | {r.get('total_units') or 0} | {r.get('failed_units') or 0} | "
                       f"{str(r.get('started_at') or r.get('created_at') or '')[:10]} | {_cell(r.get('yakhack_version'))} |")
        out += ["", _temperature(runs, t), t["prompt_docs"], ""]

    out += [f"## {t['review']}", ""]
    reviewed = [(run_id, s) for run_id, s in reviews.items() if s.get("reviewed")]
    if not reviewed:
        out += [t["no_review"], ""]
    for run_id, s in reviewed:
        out += [t["review_line"].format(run=run_id, reviewed=s["reviewed"], coded=s["coded_units"]), "",
                f"| {t['review_cols']} |", "|---|---|---|---|"]
        out += [f"| {_cell(c['name'])} | {c['accepted']} | {c['rejected']} | {c['added']} |" for c in s["categories"]]
        out.append("")

    out += [f"## {t['agreement']}", "", t["agreement_text"].format(target=AGREEMENT_TARGET), ""]
    coded = [a for a in agreements if a["result"].get("coded_by")]
    if not coded:
        out += [t["no_agreement"], ""]
    below_people: List[str] = []
    for a in coded:
        sample, result = a["sample"], a["result"]
        coders = ", ".join(f"{name} ({n})" for name, n in result["coded_by"].items())
        out += [t["sample_line"].format(size=sample.get("size"), run=sample.get("run_id"), seed=sample.get("seed"),
                                        coders=coders), "", f"| {t['kappa_cols']} |", "|---|---|---|---|---|---|"]
        for c in result["categories"]:
            for i, r in enumerate(c["comparisons"]):
                out.append(f"| {_cell(c['name']) if i == 0 else ''} | {r['a']} – {r['b']} | {r['n']} | "
                           f"{_kappa(r['kappa'], t, r)} | {_kappa(r.get('alpha'), t)} | {r['both']} / {r['only_a']} / {r['only_b']} / {r['neither']} |")
            if c.get("below_target"):
                below_people.append(c["name"])
        out.append("")

    out += [f"## {t['stability']}", ""]
    below_runs: List[str] = []
    if stability:
        identical = stability.get("identical")
        out += [t["stability_text"].format(version=stability["a"].get("version"), model=stability["a"].get("model"),
                                           prompt=stability["a"].get("prompt_version"), target=STABILITY_TARGET,
                                           identical="–" if identical is None else f"{identical:.0%}"), "",
                f"| {t['name']} | {t['kappa_cols'].split('|')[3].strip()} |", "|---|---|"]
        for c in stability["categories"]:
            if c.get("in") == "both":
                out.append(f"| {_cell(c['name'])} | {_kappa(c.get('kappa'), t, c)} |")
                if c.get("below_target"):
                    below_runs.append(c["name"])
        out.append("")
    else:
        out += [t["no_stability"], ""]

    def result(measured: bool, below: List[str]) -> str:
        if not measured:
            return t["not_measured"]
        return t["met"] if not below else f"{t['missed']} ({t['below'].format(names=', '.join(below))})"

    out += _reliability(reliability or {}, lang, t)

    out += [f"## {t['targets']}", "", f"| {t['target_cols']} |", "|---|---|",
            f"| {t['t_agree'].format(t=AGREEMENT_TARGET)} | {result(bool(coded), below_people)} |",
            f"| {t['t_stab'].format(t=STABILITY_TARGET)} | {result(bool(stability), below_runs)} |",
            f"| {t['t_evidence']} | {t['always'] if done else t['not_measured']} |", ""]
    out += [f"## {t['references']}", "", *[f"- {r}" for r in t["refs"]], "",
            "---", "", t["generated"].format(version=yakhack_version or "?", date=today or "?"), ""]
    return "\n".join(out)


def _number(value: float, lang: str, digits: int = 1) -> str:
    text = f"{value:.{digits}f}"
    return text.replace(".", ",") if lang == "de" else text


def _percent(value: float, lang: str) -> str:
    digits = 0 if round(value * 100, 1) == round(value * 100) else 1
    return f"{_number(value * 100, lang, digits)} %"


def _temperature(runs: Sequence[Dict[str, Any]], t: Dict[str, Any]) -> str:
    """The temperature each run recorded, never assumed."""
    values = {r["run_id"]: r.get("temperature") for r in runs}
    distinct = set(values.values())
    if len(distinct) == 1 and None not in distinct:
        return t["temperature"].format(t=next(iter(distinct)))
    return t["temperature_mixed"].format(runs=", ".join(
        f"{run} {t['not_recorded'] if v is None else v}" for run, v in sorted(values.items())))


def reliability_facts(episodes: Sequence[Dict[str, Any]], hypotheses: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """
    What the appendix's reliability section needs from the corpus: per episode detail
    (runner/library.py, with its provenance and summary statements) the transcription
    engine and language, the statement checks and their judges; and the hypothesis
    checks (model, prompt version, status).
    """
    transcription: Dict[tuple, int] = {}
    judges: Dict[tuple, int] = {}
    counts = {s: 0 for s in STATUSES}
    with_statements = 0
    for episode in episodes:
        provenance = episode.get("provenance") or {}
        tr = provenance.get("transcription") or {}
        key = (tr.get("asr_engine") or "unknown", tr.get("language") or episode.get("language") or "", tr.get("asr_model") or "")
        transcription[key] = transcription.get(key, 0) + 1
        statements = episode.get("summary_statements") or []
        if statements:
            with_statements += 1
            check = provenance.get("support_check") or {}
            if check.get("model"):
                jkey = (check["model"], check.get("prompt_version") or "")
                judges[jkey] = judges.get(jkey, 0) + 1
        for s in statements:
            status = s.get("status") if s.get("status") in counts else "unchecked"
            counts[status] += 1
    done = [h for h in hypotheses if h.get("status") == "done"]
    return {
        "transcription": [{"engine": e, "language": lang, "model": m, "recordings": n} for (e, lang, m), n in sorted(transcription.items())],
        "statements": {"recordings": with_statements, "counts": counts,
                       "judges": [{"model": m, "prompt_version": p, "recordings": n} for (m, p), n in sorted(judges.items())]},
        "hypotheses": [{"model": h.get("model"), "prompt_version": h.get("prompt_version")} for h in done],
    }


def _reliability(facts: Dict[str, Any], lang: str, t: Dict[str, Any]) -> List[str]:
    out = [f"## {t['reliability']}", "", t["reliability_text"], "", f"### {t['transcription']}", ""]
    rows = facts.get("transcription") or []
    if not rows:
        out += [t["no_transcripts"], ""]
    else:
        out += [f"| {t['transcription_cols']} |", "|---|---|---|---|---|"]
        for row in rows:
            figures = {f["condition"]: t["pct"].format(value=_percent(f["value"], lang), material=f["material"])
                       for f in quality.wer(row["engine"], row["language"], row.get("model"))}
            engine = f"{row['engine']} ({row['model']})" if row.get("model") else row["engine"]
            out.append(f"| {_cell(engine)} | {_cell(row['language']) or '?'} | {row['recordings']} | "
                       f"{figures.get('read', t['not_measured'])} | {figures.get('spontaneous', t['not_measured'])} |")
        d = quality.DIARIZATION[-1]
        out += ["", t["speakers"].format(value=_percent(d["value"], lang), material=d["material"]), ""]

    out += [f"### {t['statements']}", ""]
    st = facts.get("statements") or {}
    counts = st.get("counts") or {}
    total = sum(counts.values())
    if not total:
        out += [t["no_statements"], ""]
    else:
        said = ", ".join(f"{n} {t['status'][s]}" for s, n in counts.items() if n)
        out += [t["statements_line"].format(n=total, recordings=st.get("recordings", 0), counts=said), ""]
        if st.get("judges"):
            out += [f"| {t['judge_cols']} |", "|---|---|---|---|"]
            for j in st["judges"]:
                m = quality.judge(j["model"])
                kept = f"{m['true_supported'][0]} / {m['true_supported'][1]}" if m else t["not_measured"]
                caught = (f"{m['false_caught'][0]} / {m['false_caught'][1]} "
                          f"({_percent(m['false_caught'][0] / m['false_caught'][1], lang)})" if m else t["not_measured"])
                out.append(f"| {_cell(j['model'])} | {_cell(j.get('prompt_version'))} | {kept} | {caught} |")
            out.append("")
        out += [t["self_rating"], ""]

    out += [f"### {t['hypotheses']}", ""]
    hyps = facts.get("hypotheses") or []
    if not hyps:
        out += [t["no_hypotheses"], ""]
    else:
        models = ", ".join(sorted({str(h.get("model") or "?") for h in hyps}))
        prompts = ", ".join(sorted({str(h.get("prompt_version") or "?") for h in hyps}))
        out += [t["hypotheses_line"].format(n=len(hyps), models=models, prompts=prompts), "", t["hypotheses_recall"], ""]

    out += [f"### {t['limits']}", "", *[f"- {item}" for item in t["limit_items"]], ""]
    return out


def stable_pair(runs: Sequence[Dict[str, Any]]) -> Optional[tuple]:
    """The two newest finished runs with the same settings, if any (for the stability section)."""
    from runner.agreement import SETTINGS

    done = sorted((r for r in runs if r.get("status") == "done"), key=lambda r: r.get("created_at") or "", reverse=True)
    for i, newer in enumerate(done):
        for older in done[i + 1:]:
            if all(newer.get(k) == older.get(k) for k in SETTINGS) and newer.get("prompt_settings") == older.get("prompt_settings"):
                return older, newer
    return None
