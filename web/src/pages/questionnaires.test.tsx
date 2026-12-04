// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { emptyQuestion, questionnaireProblems, startsNewVersion, withKind, type Questionnaire } from "@/lib/questionnaires";
import { QuestionnaireList, QuestionnaireView } from "@/pages/questionnaires";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function render(node: React.ReactNode): HTMLElement {
  const host = document.createElement("div");
  act(() => createRoot(host).render(node));
  return host;
}

const saved: Questionnaire = {
  questionnaire_id: "qn1", podcast_name: "Newsroom Daily", episode_ids: [], title: "Feedback", description: "Sag uns, was du denkst.",
  questions: [
    { question_id: "q1", text: "Wie gefällt dir die Folge?", kind: "scale", required: true, low_label: "gar nicht", high_label: "sehr" },
    { question_id: "q2", text: "Welche Themen?", kind: "multiple", required: false, options: ["Datenschutz", "Sicherheit"] },
  ],
  version: 1, versions: [], answers: {}, results_published: false, created_at: "", created_by: "anna", updated_at: "2026-12-02T11:00:00+00:00", revision: 1, history: [],
};

describe("questionnaire rules (#85)", () => {
  it("names what keeps the form from being saved", () => {
    expect(questionnaireProblems({ title: " ", description: "", episode_ids: [], questions: [] })).toEqual(["The questionnaire has no title."]);
    expect(
      questionnaireProblems({
        title: "F", description: "", episode_ids: [],
        questions: [emptyQuestion("single"), { ...emptyQuestion("multiple"), text: "x", options: ["Ja", "ja"] }],
      }),
    ).toEqual(["Question 1 has no text.", "Question 1 has an empty option.", "Question 2 has the same option twice."]);
  });

  it("keeps text and options when the kind changes", () => {
    const choice = { question_id: "q2", text: "Welche?", kind: "single" as const, required: true, options: ["a", "b"] };
    expect(withKind(choice, "multiple")).toEqual({ ...choice, kind: "multiple" });
    expect(withKind(choice, "scale")).toEqual({ question_id: "q2", text: "Welche?", kind: "scale", required: true, low_label: "", high_label: "" });
  });

  it("warns only when answered questions change", () => {
    const changed = [{ ...saved.questions[0], text: "Neu?" }];
    expect(startsNewVersion(saved, changed)).toBe(false);
    const answered = { ...saved, answers: { "1": 4 } };
    expect(startsNewVersion(answered, saved.questions)).toBe(false);
    expect(startsNewVersion(answered, changed)).toBe(true);
  });
});

describe("questionnaire views", () => {
  it("lists questionnaires with podcast, counts and version", () => {
    const host = render(
      <QuestionnaireList
        items={[{ questionnaire_id: "qn1", podcast_name: "Newsroom Daily", episode_ids: ["e1"], title: "Feedback", description: "",
                  questions: 2, version: 2, answers: 1, results_published: true, updated_at: "2026-12-02T11:00:00+00:00", revision: 3 }]}
        onOpen={() => undefined}
      />,
    );
    expect(host.textContent).toContain("Feedback");
    expect([...host.querySelectorAll("li span")].map((s) => s.textContent)).toEqual(
      expect.arrayContaining(["Newsroom Daily", "1 recording", "2 questions", "version 2", "1 answer"]),
    );
  });

  it("shows the questions read-only with kind, options and scale labels", () => {
    const host = render(<QuestionnaireView questionnaire={saved} />);
    const items = [...host.querySelectorAll("li")].map((li) => li.textContent);
    expect(items[0]).toBe("Wie gefällt dir die Folge? (required)Scale 1–5: 1 gar nicht, 5 sehr");
    expect(items[1]).toBe("Welche Themen?Multiple choice: Datenschutz · Sicherheit");
  });
});

describe("answering (#85 slice 2)", () => {
  it("asks for required questions and at least one answer", async () => {
    const { answerProblems, answeredValues } = await import("@/lib/questionnaires");
    expect(answerProblems(saved.questions, {})).toEqual(["Question 1 needs an answer."]);
    expect(answerProblems(saved.questions, { q1: 3 })).toEqual([]);
    const optional = saved.questions.map((q) => ({ ...q, required: false }));
    expect(answerProblems(optional, { q2: [] })).toEqual(["Answer at least one question."]);
    expect(answeredValues({ q1: 3, q2: [], q3: "  Mehr Gäste ", q4: " " })).toEqual({ q1: 3, q3: "Mehr Gäste" });
  });

  it("shows each question as its kind, with the person's earlier answer", async () => {
    const { AnswerForm } = await import("@/pages/questionnaires");
    const changes: unknown[] = [];
    const host = render(
      <AnswerForm
        questionnaire={saved}
        episodes={[]}
        episode=""
        onEpisode={() => undefined}
        values={{ q1: 4, q2: ["Sicherheit"] }}
        onChange={(v) => changes.push(v)}
        answeredAt="2026-12-02T12:00:00+00:00"
      />,
    );
    expect(host.querySelectorAll("input[type=radio][name=a-q1]")).toHaveLength(5);
    expect((host.querySelector("#a-q1-4") as HTMLInputElement).checked).toBe(true);
    expect(host.textContent).toContain("1 = gar nicht");
    expect((host.querySelector("#a-q2-1") as HTMLInputElement).checked).toBe(true);
    expect(host.textContent).toContain("Sending again replaces it.");
    act(() => (host.querySelector("#a-q2-0") as HTMLInputElement).click());
    expect(changes.at(-1)).toEqual({ q1: 4, q2: ["Sicherheit", "Datenschutz"] });
  });

  it("asks for the episode first when the questionnaire is about single episodes", async () => {
    const { AnswerForm } = await import("@/pages/questionnaires");
    const host = render(
      <AnswerForm
        questionnaire={{ ...saved, episode_ids: ["e1"] }}
        episodes={[{ id: "e1", title: "Folge 1" }]}
        episode=""
        onEpisode={() => undefined}
        values={{}}
        onChange={() => undefined}
      />,
    );
    expect(host.querySelector("#a-episode option[value=e1]")?.textContent).toBe("Folge 1");
    expect(host.querySelector("input[type=radio]")).toBeNull();
  });
});

describe("results (#85 slice 3)", () => {
  it("shows shares, the scale mean and free-text answers", async () => {
    const { ResultsView } = await import("@/pages/questionnaires");
    const { share } = await import("@/lib/questionnaires");
    expect(share(1, 4)).toBe("1 of 4 (25 %)");
    expect(share(0, 0)).toBe("0");
    const host = render(
      <ResultsView
        answers={4}
        questions={[
          { question_id: "q1", text: "Wie gefällt dir die Folge?", kind: "scale", answered: 4, mean: 3.5, low_label: "gar nicht", high_label: "sehr",
            scale: [1, 2, 3, 4, 5].map((value) => ({ value, count: value === 3 || value === 4 ? 2 : 0 })) },
          { question_id: "q2", text: "Themen?", kind: "multiple", answered: 3, options: [{ option: "Datenschutz", count: 3 }, { option: "Politik", count: 1 }] },
          { question_id: "q3", text: "Was fehlt?", kind: "text", answered: 1, texts: ["Mehr Gäste"] },
        ]}
      />,
    );
    expect(host.textContent).toContain("4 answers");
    expect(host.textContent).toContain("Mean 3.5 (1 = gar nicht, 5 = sehr)");
    const rows = [...host.querySelectorAll("section[aria-label='Themen?'] tr")].map((tr) => tr.textContent);
    expect(rows).toEqual(["Datenschutz3 of 3 (100 %)", "Politik1 of 3 (33 %)"]);
    expect(host.querySelector("section[aria-label='Was fehlt?'] li")?.textContent).toBe("Mehr Gäste");
  });

  it("says when a version has no answers", async () => {
    const { ResultsView } = await import("@/pages/questionnaires");
    expect(render(<ResultsView answers={0} questions={[]} />).textContent).toBe("No answers to this version yet.");
  });
});
