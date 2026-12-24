"use client";

import type { Slide } from "../types/slide";
import SlideScale from "./PresentationRender";
import { shouldRenderTemplateV2HtmlPreview, TemplateV2HtmlSlidePreview } from "./TemplateV2HtmlSlidePreview";

export default function SlideCover({ slide, fonts, version }: {
  slide: Slide;
  fonts?: unknown;
  version?: unknown;
}) {
  return (
    <div aria-hidden="true" className="slide-theme pointer-events-none absolute inset-0 overflow-hidden bg-white" inert>
      {!slide.html_content?.trim() && shouldRenderTemplateV2HtmlPreview(slide, version) ? (
        <TemplateV2HtmlSlidePreview slide={slide} fonts={fonts} />
      ) : (
        <SlideScale slide={slide} fonts={fonts} isEditMode={false} isClickable={false} fitToContainer />
      )}
    </div>
  );
}
