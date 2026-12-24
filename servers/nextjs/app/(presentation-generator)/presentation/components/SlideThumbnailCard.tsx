import React, { forwardRef, memo, useCallback } from "react";
import type { Slide } from "../../types/slide";
import { useNearViewport } from "@/app/hooks/useNearViewport";
import SlideCover from "../../components/SlideCover";
import { PRESENTATION_SLIDE_FONT_CLASS } from "../utils/applyPresentationThemeDom";

interface SlideThumbnailCardProps extends React.HTMLAttributes<HTMLDivElement> {
  slide: Slide;
  index: number;
  selected: boolean;
  fonts?: unknown;
  presentationVersion?: unknown;
}

const SlideThumbnailCardComponent = forwardRef<
  HTMLDivElement,
  SlideThumbnailCardProps
>(
  (
    {
      slide,
      index,
      selected,
      fonts,
      presentationVersion,
      className = "",
      style,
      ...props
    },
    ref
  ) => {
    const { isNearViewport, ref: setViewportRoot } =
      useNearViewport<HTMLDivElement>({
        forceActive: selected,
        rootMargin: "72px 0px",
        rootSelector: "[data-slide-thumbnail-scroll-container='true']",
      });
    const setRootRef = useCallback(
      (node: HTMLDivElement | null) => {
        setViewportRoot(node);
        if (typeof ref === "function") {
          ref(node);
        } else if (ref) {
          ref.current = node;
        }
      },
      [ref, setViewportRoot],
    );
    return (
      <div
        ref={setRootRef}
        data-slide-thumbnail-active={isNearViewport ? "true" : "false"}
        data-slide-thumbnail-index={index}
        aria-current={selected ? "true" : undefined}
        style={style}
        className={`relative flex w-full cursor-pointer items-start justify-between transition-opacity duration-200 ${className}`}
        {...props}
      >
        <p
          className={`pointer-events-none shrink-0 whitespace-nowrap text-[12px] leading-normal ${
            selected
              ? "font-semibold text-[#7A5AF8]"
              : "font-normal text-[#333333]"
          }`}
        >
          {index + 1}
        </p>

        <div
          className={`${PRESENTATION_SLIDE_FONT_CLASS} relative aspect-video w-[calc(100%-23px)] shrink-0 overflow-hidden rounded-[4px] bg-white transition-[border-color,box-shadow] duration-200 ${
            selected
              ? "border-2 border-[#7A5AF8] shadow-[0_0_0_3px_rgba(122,90,248,0.16)]"
              : "border border-[#EDEEEF]"
          }`}
        >
          {isNearViewport && (
            <SlideCover slide={slide} fonts={fonts} version={presentationVersion} />
          )}
        </div>
      </div>
    );
  }
);

SlideThumbnailCardComponent.displayName = "SlideThumbnailCard";

export const SlideThumbnailCard = memo(
  SlideThumbnailCardComponent,
  (previous, next) =>
    previous.slide === next.slide &&
    previous.index === next.index &&
    previous.selected === next.selected &&
    previous.fonts === next.fonts &&
    previous.presentationVersion === next.presentationVersion &&
    previous.className === next.className &&
    previous.style === next.style
);

SlideThumbnailCard.displayName = "Memo(SlideThumbnailCard)";
