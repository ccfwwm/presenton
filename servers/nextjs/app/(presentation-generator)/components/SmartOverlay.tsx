"use client";

import { useState } from "react";
import { useDispatch } from "react-redux";
import { Layers, TextCursorInput } from "lucide-react";
import { TemplateV2KonvaSlide } from "@/components/slide-editor/surface/TemplateV2KonvaSlide";
import type { TemplateV2Layout } from "@/components/slide-editor/importing/template-v2-import";
import { hasTemplateV2RenderableUi } from "@/lib/template-v2-json-to-html";
import { updateSmartOverlay } from "@/store/slices/presentationGeneration";
import { TemplateV2HtmlSlidePreview } from "./TemplateV2HtmlSlidePreview";

const emptyLayout = { id: "smart-overlay", background: "transparent", components: [], elements: [] };
type OverlayProps = { layout?: TemplateV2Layout; fonts?: unknown };

// Keep the original Smart HTML independent of manually inserted components.
export function SmartOverlayPreview({ layout, fonts }: OverlayProps) {
  if (!hasTemplateV2RenderableUi(layout)) return null;
  return (
    <div className="pointer-events-none absolute inset-0 z-10" data-smart-overlay="preview">
      <TemplateV2HtmlSlidePreview
        slide={{ ui: { ...layout, background: "transparent" } }}
        fonts={fonts} fixedSize transparent
      />
    </div>
  );
}

export function SmartOverlayEditor({ layout, fonts, slideIndex, slideId, presentationId, scale }: OverlayProps & {
  slideIndex: number;
  slideId?: string;
  presentationId?: string;
  scale: number;
}) {
  const dispatch = useDispatch();
  const [editLayer, setEditLayer] = useState(false);
  const hasItems = hasTemplateV2RenderableUi(layout);
  const active = hasItems && editLayer;
  return (
    <>
      <div
        data-smart-overlay="editor"
        className={`absolute inset-0 z-10 ${active ? "" : "pointer-events-none [&_*]:!pointer-events-none"}`}
      >
        <TemplateV2KonvaSlide
          overlay
          layout={layout ?? emptyLayout}
          isEditMode={active}
          isSelected={active}
          slideId={slideId}
          presentationId={presentationId}
          slideIndex={slideIndex}
          renderIndex={slideIndex}
          fonts={fonts}
          displayScale={scale}
          onLayoutChange={(next) => {
            dispatch(updateSmartOverlay({ index: slideIndex, slideId, layout: next }));
            setEditLayer(true);
          }}
        />
      </div>
      {hasItems && (
        <button
          type="button"
          data-inline-edit-ignore="true"
          aria-pressed={active}
          onClick={() => setEditLayer(!active)}
          className="absolute end-3 top-3 z-20 flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-lg font-medium text-zinc-800 shadow-sm hover:text-violet-600 focus-visible:ring-2 focus-visible:ring-violet-500 dark:border-zinc-600 dark:bg-zinc-800 dark:text-zinc-100"
        >
          {active ? <TextCursorInput size={20} /> : <Layers size={20} />}
          {active ? "编辑原稿" : "编辑组件"}
        </button>
      )}
    </>
  );
}
