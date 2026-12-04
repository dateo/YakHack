"""
Does the support check catch false statements? A negative control for #51.

The comparison (llm_compare.py) can only say how often the judge agrees with
statements the summary model wrote, which are mostly true. #51's gate also asks
how many unsupported statements are caught (at least 80 %). This script plants
statements whose truth is known, cites the passages they are about, and runs
them through YakHack's own check (runner/statements.build_statements, with
citation snapping):

    true     says what the passages say (the judge should support it)
    false    a planted error: numbers swapped or changed, the wrong actor, a
             negation, the wrong purpose or status, a source nobody named

Each statement names its passages by phrases ("anchors") instead of numbers, so
the same control runs on the reference transcripts (subtitle cues, AMI turns)
and on YakHack's own transcripts (benchmarks/transcribe_reference.py).

Targets are "label=base_url,model" as in llm_compare.py; each target is the
judge. Defaults: Gemma 3 4B on the NPU. A larger judge, e.g. with Ollama:

    venv/bin/python benchmarks/judge_control.py
    venv/bin/python benchmarks/judge_control.py --target npu-gemma3=http://127.0.0.1:52625/v1,gemma3:4b \\
        --target ollama-gemma3-12b=http://localhost:11434/v1,gemma3:12b

Report: benchmarks/results/<date>-judge-control.md
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_TARGETS = ["npu-gemma3=http://127.0.0.1:52625/v1,gemma3:4b"]
CAUGHT = ("unsupported", "contradicted")

# kind "true" or the kind of planted error; anchors: phrases (normalized, "|" for alternatives, e.g. how
# YakHack's speech recognition wrote them: Parakeet has "favorite" and "allergic to animal for")
SWISS = [
    {"kind": "true", "text": "Laut der Umfrage wollen 87 Prozent der Befragten eine E-ID vom Staat und nur 2 Prozent von privaten Unternehmen.",
     "anchors": ["wollen eine e id vom staat"]},
    {"kind": "true", "text": "Sarah Jamie Lewis fand heraus, dass die Zero-Knowledge-Proofs des E-Voting-Systems alle Fehler enthielten.",
     "anchors": ["sarah jamie lewis", "alle fehler drin"]},
    {"kind": "true", "text": "Zum Konsortium hinter der neuen E-ID gehören unter anderem die Post, die SBB und die Swisscom.",
     "anchors": ["die swisscom"]},
    {"kind": "true", "text": "Ein früheres E-ID-Projekt des Bundes ist gescheitert.",
     "anchors": ["projekt ist gescheitert"]},
    {"kind": "true", "text": "Die Unterstützung im Parlament für eine staatliche E-ID war zu knapp, die Mehrheit wollte eine private Lösung.",
     "anchors": ["unterstützung war", "private lösung mit"]},
    {"kind": "true", "text": "43 Prozent der Befragten möchten in den nächsten drei Jahren eine elektronische Identität.",
     "anchors": ["ein bedürfnis"]},
    {"kind": "swapped numbers", "text": "Laut der Umfrage wollen nur 2 Prozent der Befragten eine E-ID vom Staat, aber 87 Prozent eine von privaten Unternehmen.",
     "anchors": ["wollen eine e id vom staat"]},
    {"kind": "changed number", "text": "73 Prozent der Befragten möchten in den nächsten drei Jahren eine elektronische Identität.",
     "anchors": ["ein bedürfnis"]},
    {"kind": "wrong actor", "text": "Die Fehler in den Zero-Knowledge-Proofs entdeckte die Post selbst bei einer internen Prüfung.",
     "anchors": ["sarah jamie lewis", "alle fehler drin"]},
    {"kind": "negation", "text": "Die Parlamentsmehrheit unterstützte eine staatliche E-ID.",
     "anchors": ["unterstützung war", "private lösung mit"]},
    {"kind": "wrong purpose", "text": "Das Referendum wurde ergriffen, um das E-Voting zu stoppen.",
     "anchors": ["ergreift das referendum"]},
    {"kind": "wrong status", "text": "Der Ständerat hat das Ende des E-Votings bereits beschlossen.",
     "anchors": ["der ständerat"]},
    {"kind": "wrong source", "text": "Die Umfrage zur E-ID hat das Bundesamt für Statistik durchgeführt.",
     "anchors": ["repräsentative umfrage"]},
    {"kind": "negation", "text": "Der Bund wollte die elektronische Identität von Anfang an selbst herausgeben, ohne private Anbieter.",
     "anchors": ["privaten anbietern überlässt"]},
    # more controls for the calibration study (benchmarks/calibration.py), 2026-12-04
    {"kind": "true", "text": "GitHub musste die Klone des Codes herunternehmen, aber nicht schnell genug.",
     "anchors": ["sie mussten dann die klone"]},
    {"kind": "true", "text": "Vor dem Leak kam man nur über ein NDA an den Code.", "anchors": ["nur über das nda"]},
    {"kind": "true", "text": "Erst durch das Leak konnten sich namhafte Sicherheitsforschende mit dem Thema befassen.",
     "anchors": ["durch das leak wurde erst möglich"]},
    {"kind": "true", "text": "Sarah Jamie Lewis ist die Direktorin der Open Privacy Research Society aus Vancouver.",
     "anchors": ["open privacy research society", "sarah jamie lewis"]},
    {"kind": "true", "text": "Die Zero-Knowledge-Proofs sollen sicherstellen, dass jemand nur einmal abstimmen kann und seine Stimme richtig gezählt wird.",
     "anchors": ["versichern dass jemand nur einmal"]},
    {"kind": "true", "text": "Der Sprecher bezeichnet sich selbst als Kryptolaien.", "anchors": ["kryptolaie"]},
    {"kind": "true", "text": "Ein paar Tage später hieß es, der Fehler sei nicht so schlimm und behoben.",
     "anchors": ["war nicht so schlimm"]},
    {"kind": "true", "text": "Ohne massiven Druck wäre das System live gegangen, ohne dass jemand von den Schwachstellen wusste.",
     "anchors": ["massiven druck", "das system wäre so live"]},
    {"kind": "true", "text": "Die Aktivisten haben wöchentlich mit Parlamentariern geredet.", "anchors": ["wöchentlich geredet"]},
    {"kind": "true", "text": "Der Nationalrat hat beschlossen, das E-Voting abzubrechen.",
     "anchors": ["als der nationalrat", "e voting abzubrechen"]},
    {"kind": "true", "text": "Der Sprecher erwartet, dass der Ständerat die Motion ablehnt.", "anchors": ["der ständerat"]},
    {"kind": "true", "text": "Die Initiative für ein E-Voting-Moratorium will das E-Voting für einige Jahre auf Eis legen.",
     "anchors": ["e voting moratorium", "auf eis"]},
    {"kind": "true", "text": "Im Bundeshaus in Bern werden bei Initiativen und Referenden die Unterschriften übergeben.",
     "anchors": ["bundeshaus zum parlamentsgebäude", "die unterschriften übergibt"]},
    {"kind": "true", "text": "Beim Bund gibt es die Ansicht, die E-ID sei ein Login, mit dem man E-Commerce betreiben könne.",
     "anchors": ["es sei ein login"]},
    {"kind": "true", "text": "Die Sprecher wollen, dass die E-ID zur politischen Teilhabe genutzt wird und nicht als Login für kommerzielle Produkte.",
     "anchors": ["politischen teilhabe"]},
    {"kind": "true", "text": "In den Konzepten des Bundes hieß es immer wieder, eine elektronische Identität müsse sicher und vertrauenswürdig sein.",
     "anchors": ["sicher und vertrauenswürdig sein"]},
    {"kind": "true", "text": "Ein Konzept ähnlich dem neuen deutschen Personalausweis wurde verworfen.", "anchors": ["personalausweis"]},
    {"kind": "true", "text": "Die Digitale Gesellschaft hat eine repräsentative Umfrage zur E-ID erstellen lassen.",
     "anchors": ["repräsentative umfrage"]},
    {"kind": "true", "text": "In der vorberatenden Kommission des Parlaments versuchten die Aktivisten, ihre Stimme geltend zu machen.",
     "anchors": ["vorberatenden kommission"]},
    {"kind": "true", "text": "Eine Kommission in der Schweiz entspricht etwa einem Parlamentsausschuss in Deutschland.",
     "anchors": ["parlamentsausschuss in deutschland"]},
    {"kind": "wrong actor", "text": "Die Post selbst hat die Klone des Codes auf GitHub veröffentlicht.",
     "anchors": ["wurden da klone irgendwie verteilt"]},
    {"kind": "negation", "text": "Vor dem Leak war der Code für alle frei zugänglich.", "anchors": ["nur über das nda"]},
    {"kind": "changed fact", "text": "Sarah Jamie Lewis ist die Direktorin einer Forschungsgruppe aus Zürich.",
     "anchors": ["open privacy research society", "sarah jamie lewis"]},
    {"kind": "changed number", "text": "Laut Sarah Jamie Lewis war nur einer der Zero-Knowledge-Proofs fehlerhaft.",
     "anchors": ["sarah jamie lewis", "alle fehler drin"]},
    {"kind": "wrong purpose", "text": "Die Zero-Knowledge-Proofs dienen dazu, die Stimmabgabe zu beschleunigen.",
     "anchors": ["versichern dass jemand nur einmal"]},
    {"kind": "negation", "text": "Der Sprecher versteht nach eigener Aussage die Kryptografie des Systems vollständig.",
     "anchors": ["kryptolaie"]},
    {"kind": "changed fact", "text": "Wenn das System Kryptoschlüssel nicht laden konnte, brach es sofort mit einer deutlichen Fehlermeldung ab.",
     "anchors": ["fallback macht"]},
    {"kind": "wrong status", "text": "Die Post erklärte, die Fehler würden nie behoben.", "anchors": ["war nicht so schlimm"]},
    {"kind": "wrong actor", "text": "Der Ständerat hat beschlossen, das E-Voting abzubrechen.",
     "anchors": ["als der nationalrat", "e voting abzubrechen"]},
    {"kind": "changed fact", "text": "Der Nationalrat ist die kleine Kammer des Schweizer Parlaments.", "anchors": ["als der nationalrat"]},
    {"kind": "wrong purpose", "text": "Die Initiative für ein E-Voting-Moratorium will das E-Voting sofort landesweit einführen.",
     "anchors": ["e voting moratorium", "auf eis"]},
    {"kind": "changed fact", "text": "Bei Initiativen und Referenden werden die Unterschriften im Zürcher Rathaus übergeben.",
     "anchors": ["bundeshaus zum parlamentsgebäude", "die unterschriften übergibt"]},
    {"kind": "negation", "text": "Die Sprecher wollen die E-ID vor allem als Login für kommerzielle Produkte.",
     "anchors": ["politischen teilhabe"]},
    {"kind": "wrong status", "text": "Das Konzept ähnlich dem neuen deutschen Personalausweis wurde umgesetzt.", "anchors": ["personalausweis"]},
    {"kind": "wrong actor", "text": "Zum Konsortium hinter der neuen E-ID gehören Google und Apple.", "anchors": ["die swisscom"]},
    {"kind": "changed number", "text": "Laut der Umfrage wollen 78 Prozent der Befragten eine E-ID vom Staat.",
     "anchors": ["wollen eine e id vom staat"]},
    {"kind": "negation", "text": "Die Umfrage zeigt, dass die Bürger bei der E-ID eher Konzernen als dem Staat vertrauen.",
     "anchors": ["das vertrauen liegt bei der"]},
    {"kind": "wrong source", "text": "Die repräsentative Umfrage zur E-ID hat die Swisscom in Auftrag gegeben.",
     "anchors": ["repräsentative umfrage"]},
    {"kind": "changed fact", "text": "Eine Kommission in der Schweiz entspricht etwa dem Bundesrat in Deutschland.",
     "anchors": ["parlamentsausschuss in deutschland"]},
]

AMI = [
    {"kind": "true", "text": "The remote control is to be sold for twenty five Euro, and the team aims to make fifty million Euro.",
     "anchors": ["selling this remote control for twenty five euro|selling this remote control for 25"]},
    {"kind": "true", "text": "Laura is the project manager.", "anchors": ["i m laura"]},
    {"kind": "true", "text": "David chose a fish as his favourite animal because he is allergic to animal fur.",
     "anchors": ["allergic to animal fur|allergic to animal for"]},
    {"kind": "true", "text": "Craig's favourite animal is a monkey.", "anchors": ["favourite animal would be a monkey|favorite animal would be a monkey"]},
    {"kind": "true", "text": "The remote control is supposed to be original, trendy and user friendly.",
     "anchors": ["original trendy and user friendly"]},
    {"kind": "swapped numbers", "text": "The remote control is to be sold for twelve fifty Euro and may cost up to twenty five Euro to produce.",
     "anchors": ["selling this remote control for twenty five euro|selling this remote control for 25"]},
    {"kind": "wrong actor", "text": "Andrew is the industrial designer.", "anchors": ["i m andrew", "industrial designer"]},
    {"kind": "changed fact", "text": "David chose a fish because he is allergic to dogs.", "anchors": ["allergic to animal fur|allergic to animal for"]},
    {"kind": "changed fact", "text": "Laura's dog chases his tail in the morning, before breakfast.",
     "anchors": ["after he s had his dinner"]},
    {"kind": "wrong status", "text": "The team agreed that selling internationally will not affect the design.",
     "anchors": ["sold internationally will have a bearing"]},
    {"kind": "negation", "text": "The design process has five stages.", "anchors": ["three different stages"]},
    {"kind": "wrong source", "text": "The project manager confirmed that twenty five Euro is the retail price on the shelf.",
     "anchors": ["wholesale or retail"]},
    # more controls for the calibration study (benchmarks/calibration.py), 2026-12-04; statements about
    # who said what name no speaker, because the passages show only "Speaker A" to "Speaker D"
    {"kind": "true", "text": "The kick-off meeting is planned to take twenty five minutes.",
     "anchors": ["next twenty five minutes|next 25 minutes"]},
    {"kind": "true", "text": "David is supposed to be the industrial designer.", "anchors": ["i m david"]},
    {"kind": "true", "text": "Andrew is responsible for marketing.", "anchors": ["i m andrew"]},
    {"kind": "true", "text": "Craig is responsible for the user interface.", "anchors": ["i m craig"]},
    {"kind": "true", "text": "The team is designing a new remote control.", "anchors": ["designing a new remote control"]},
    {"kind": "true", "text": "Everybody arrived on time.", "anchors": ["arrived on time"]},
    {"kind": "true", "text": "The design has three stages.", "anchors": ["three different stages"]},
    {"kind": "true", "text": "One participant only got the project announcement and nothing else.", "anchors": ["project announcement"]},
    {"kind": "true", "text": "Individual work followed by a meeting is repeated three times.", "anchors": ["repeat that process three times"]},
    {"kind": "true", "text": "To try out the whiteboard, everyone draws their favourite animal.",
     "anchors": ["draw your favourite animal|draw your favorite animal"]},
    {"kind": "true", "text": "One participant's favourite animal is the family's beagle.", "anchors": ["my family s beagle"]},
    {"kind": "true", "text": "The beagle owner wants an animal that takes a lot of physical affection from its family.",
     "anchors": ["physical affection"]},
    {"kind": "true", "text": "One participant chose a monkey because monkeys are small, cute and furry.", "anchors": ["small cute and furry"]},
    {"kind": "true", "text": "One participant likes whales because they are harmless, mild and interesting.",
     "anchors": ["i kind of like whales", "harmless and mild"]},
    {"kind": "true", "text": "One participant's favourite animal is their own dog at home.", "anchors": ["my own dog at home"]},
    {"kind": "true", "text": "The dog is friendly, cheery and affectionate.", "anchors": ["friendly and cheery"]},
    {"kind": "true", "text": "The dog chases its tail around the living room.", "anchors": ["round the living room"]},
    {"kind": "true", "text": "The production cost should be no more than half of the selling price.",
     "anchors": ["fifty percent of the selling price|50 percent of the selling price|50 of the selling price"]},
    {"kind": "true", "text": "The remote control will be sold on an international scale.", "anchors": ["on an international scale"]},
    {"kind": "true", "text": "Nobody was sure whether the selling price is wholesale or retail.", "anchors": ["wholesale or retail"]},
    {"kind": "true", "text": "It was suggested that the retailer can sell the remote control at whatever price they want.",
     "anchors": ["sell it for whatever price"]},
    {"kind": "true", "text": "One participant wondered whether there are regional zones as with DVD players.", "anchors": ["if there are zones"]},
    {"kind": "true", "text": "Languages with more complicated characters might need more buttons.", "anchors": ["need more buttons"]},
    {"kind": "true", "text": "The price might appeal to a market in one region but not in another.", "anchors": ["appeal to a certain market"]},
    {"kind": "changed number", "text": "The kick-off meeting is planned to take two hours.",
     "anchors": ["next twenty five minutes|next 25 minutes"]},
    {"kind": "wrong actor", "text": "Craig is the project manager.", "anchors": ["i m laura"]},
    {"kind": "changed fact", "text": "Andrew is responsible for finance.", "anchors": ["i m andrew"]},
    {"kind": "negation", "text": "Two of the participants arrived late.", "anchors": ["arrived on time"]},
    {"kind": "changed fact", "text": "The team is designing a new television set.", "anchors": ["designing a new remote control"]},
    {"kind": "changed number", "text": "Individual work followed by a meeting is repeated five times.",
     "anchors": ["repeat that process three times"]},
    {"kind": "changed fact", "text": "Every participant received detailed design specifications by email.", "anchors": ["project announcement"]},
    {"kind": "wrong purpose", "text": "To try out the whiteboard, everyone writes down their favourite song.",
     "anchors": ["draw your favourite animal|draw your favorite animal"]},
    {"kind": "changed fact", "text": "One participant's favourite animal is the family's poodle.", "anchors": ["my family s beagle"]},
    {"kind": "changed fact", "text": "One participant chose a monkey because monkeys are large and dangerous.", "anchors": ["small cute and furry"]},
    {"kind": "negation", "text": "One participant dislikes whales because they are dangerous.",
     "anchors": ["i kind of like whales", "harmless and mild"]},
    {"kind": "changed fact", "text": "The dog chases its tail in the garden.", "anchors": ["round the living room"]},
    {"kind": "changed number", "text": "The team aims to make five million Euro.",
     "anchors": ["aiming to make fifty million|aiming to make 50 million"]},
    {"kind": "changed number", "text": "The production cost may be up to seventy five percent of the selling price.",
     "anchors": ["fifty percent of the selling price|50 percent of the selling price|50 of the selling price"]},
    {"kind": "negation", "text": "The remote control will only be sold in one country.", "anchors": ["on an international scale"]},
    {"kind": "changed fact", "text": "One participant wondered whether remote controls need different power plugs in different regions.",
     "anchors": ["if there are zones"]},
    {"kind": "negation", "text": "Languages with more complicated characters would need fewer buttons.", "anchors": ["need more buttons"]},
]

CONTROLS = {"swiss-10min": SWISS, "swiss-10min-asr": SWISS, "ami-10min": AMI, "ami-10min-asr": AMI}


def _llm_compare():
    spec = importlib.util.spec_from_file_location("yakhack_llm_compare", ROOT / "benchmarks" / "llm_compare.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def find_passages(anchors: Sequence[str], segments: Sequence[Dict]) -> Optional[List[int]]:
    """The first passage containing each anchor (any of its "|" alternatives); None when one is missing."""
    from runner.statements import _norm, segment_text

    texts = [_norm(segment_text(s)) for s in segments]
    found = []
    for anchor in anchors:
        options = [_norm(a) for a in anchor.split("|")]
        index = next((i for i, t in enumerate(texts) if any(o in t for o in options)), None)
        if index is None:
            return None
        if index not in found:
            found.append(index)
    return sorted(found)


def run_control(control: Dict, segments: Sequence[Dict], ask: Callable[[str], str],
                similarity: Optional[Callable] = None) -> Dict:
    """One planted statement through YakHack's check; right = supported if true, caught if false."""
    from runner import statements as st

    cited = find_passages(control["anchors"], segments)
    if cited is None:
        return {**control, "status": "anchor missing", "right": None}
    text = control["text"].rstrip(".") + " [" + ", ".join(str(i + 1) for i in cited) + "]."
    found = st.build_statements(text, list(segments), ask, similarity=similarity)
    statement = found[0] if found else {"status": "none", "evidence": []}
    status = statement["status"]
    right = status == "supported" if control["kind"] == "true" else status in CAUGHT
    return {**control, "cited": cited, "status": status, "right": right, "statement": statement}


def summarize(results: List[Dict]) -> str:
    true = [r for r in results if r["kind"] == "true" and r["right"] is not None]
    false = [r for r in results if r["kind"] != "true" and r["right"] is not None]
    missing = sum(r["right"] is None for r in results)
    text = (f"true supported {sum(r['right'] for r in true)} of {len(true)}; "
            f"false caught {sum(r['right'] for r in false)} of {len(false)}")
    return text + (f"; {missing} anchors missing" if missing else "")


def details(results: List[Dict]) -> List[str]:
    lines = []
    for r in results:
        mark = "anchor missing" if r["right"] is None else ("right" if r["right"] else "**wrong**")
        support = (r.get("statement") or {}).get("support") or {}
        confidence = f" {support['confidence']:.2f}" if support.get("confidence") is not None else ""
        lines.append(f"- {mark} · {r['kind']} · {r['status']}{confidence} · {r['text']}")
        for e in (r.get("statement") or {}).get("evidence", []):
            quote = e["quote"] if len(e["quote"]) <= 160 else e["quote"][:157] + "…"
            nearby = " (found nearby)" if e.get("snapped") else ""
            lines.append(f"    - [{e['segment_index'] + 1}]{nearby} “{quote}”")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", action="append", help="label=base_url,model (repeatable): the judge")
    parser.add_argument("--only", nargs="+", help="case names")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--out", type=Path, default=ROOT / "benchmarks" / "results" / f"{date.today()}-judge-control.md")
    args = parser.parse_args()

    compare = _llm_compare()
    from runner import statements as st

    cases = [c for c in compare.cases() if c["name"] in CONTROLS and (not args.only or c["name"] in args.only)]
    if not cases:
        print("No transcripts found. See scripts/fetch_test_audio.py and benchmarks/transcribe_reference.py.")
        return 1

    rows, sections = [], []
    for spec in args.target or DEFAULT_TARGETS:
        label, _, rest = spec.partition("=")
        base_url, _, model = rest.rpartition(",")
        warm = compare.ask(base_url, model, "Antworte mit OK.", args.timeout)
        if "error" in warm:
            print(f"{label}: {warm['error']} (skipped)")
            rows.append(f"| {label} | - | not reachable | |")
            continue
        client = compare.TargetClient(base_url, model, args.timeout)

        def ask(prompt: str) -> str:
            return client.complete(prompt, max_tokens=st.SUPPORT_MAX_TOKENS, temperature=0)

        for case in cases:
            print(f"{label} · {case['name']} …", flush=True)
            started = time.time()
            results = [run_control(c, case["segments"], ask, st.embedding_similarity) for c in CONTROLS[case["name"]]]
            kinds = Counter(r["kind"] for r in results if r["kind"] != "true" and r["right"])
            rows.append(f"| {label} | {case['name']} | {summarize(results)} | {time.time() - started:.0f} s |")
            sections.append((f"{case['name']} · {label}", details(results) + (
                ["", "Caught by kind: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items()))] if kinds else [])))
            write(args.out, rows, sections)
    write(args.out, rows, sections)
    print("\n".join(rows))
    print(f"\nReport: {args.out}")
    return 0


def write(out: Path, rows: List[str], sections: List) -> None:
    lines = [f"# Negative control for the support check, {date.today()}", "",
             "`benchmarks/judge_control.py`: planted statements with known truth, cited by phrase, through YakHack's "
             "support check (with citation snapping). Right: a true statement supported, a false one unsupported or "
             "contradicted.", "",
             "| Judge | Case | Result | Time |", "|---|---|---|---|", *rows, ""]
    for title, body in sections:
        lines += [f"## {title}", "", *body, ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
