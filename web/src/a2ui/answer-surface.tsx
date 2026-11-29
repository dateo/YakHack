import { useEffect, useState } from "react";
import { A2uiSurface, type ReactCatalogComponent } from "@a2ui/react";
import { MessageProcessor, type ActionPayload } from "@a2ui/web_core/v1_0";
import { answerCatalog } from "@/a2ui/catalog";

/** Actions an answer surface can send: "ask" a suggested follow-up question. */
export type AnswerAction = { name: "ask"; question: string };

/**
 * One processor for the page; each answer is its own surface in it. Actions
 * are handled in the app (they start a new question); anything unknown or
 * malformed is ignored.
 */
export function createAnswerProcessor(onAction?: (action: AnswerAction) => void) {
  return new MessageProcessor<ReactCatalogComponent>([answerCatalog], (payload: ActionPayload) => {
    const question = payload.context?.question;
    if (payload.name === "ask" && typeof question === "string" && question.trim()) {
      onAction?.({ name: "ask", question: question.trim() });
    }
  });
}

export type AnswerProcessor = ReturnType<typeof createAnswerProcessor>;

/** Renders the surface with this id once its createSurface message has arrived. */
export function AnswerSurface({ processor, surfaceId }: { processor: AnswerProcessor; surfaceId: string }) {
  const [surface, setSurface] = useState(() => processor.getSurfaces().get(surfaceId));
  useEffect(() => {
    setSurface(processor.getSurfaces().get(surfaceId));
    const created = processor.onSurfaceCreated((s) => s.id === surfaceId && setSurface(s));
    const deleted = processor.onSurfaceDeleted((id) => id === surfaceId && setSurface(undefined));
    return () => {
      created.unsubscribe();
      deleted.unsubscribe();
    };
  }, [processor, surfaceId]);
  return surface ? <A2uiSurface surface={surface} /> : null;
}
