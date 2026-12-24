import { useEffect, useRef, useState } from "react";
import { GripVertical } from "lucide-react";

const sizes = {
  left: { min: 132, initial: 165, max: 360, label: "调整缩略图栏宽度" },
  right: { min: 336, initial: 383, max: 640, label: "调整工具栏宽度" },
};

export default function PanelResizeHandle({ side }: { side: keyof typeof sizes }) {
  const { min, initial, max, label } = sizes[side];
  const handle = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; width: number } | null>(null);
  const [width, setWidth] = useState(initial);
  const direction = side === "left" ? 1 : -1;
  const key = `presenton.editor.${side}Width`;

  function resize(next: number, remember = false) {
    const host = handle.current?.parentElement;
    if (!host) return;
    const value = Math.max(min, Math.min(max, Math.round(next)));
    host.style.setProperty("--panel-width", `${value}px`);
    setWidth(value);
    if (remember) {
      try { localStorage.setItem(key, String(value)); } catch { /* Storage may be disabled. */ }
    }
  }

  useEffect(() => {
    try {
      const saved = Number(localStorage.getItem(key));
      if (saved >= min && saved <= max) resize(saved);
    } catch { /* Use the initial width. */ }
  }, [key, min, max]);

  return (
    <div
      ref={handle}
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={width}
      tabIndex={0}
      title={`${label}，双击恢复默认宽度`}
      className={`group absolute inset-y-0 z-[75] w-3 touch-none select-none cursor-col-resize outline-none ${side === "left" ? "-right-1.5" : "-left-1.5 hidden xl:block"}`}
      onPointerDown={(event) => {
        if (event.button !== 0 || !event.isPrimary) return;
        drag.current = { x: event.clientX, width: event.currentTarget.parentElement!.offsetWidth };
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={(event) => {
        if (!drag.current || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
        resize(drag.current.width + direction * (event.clientX - drag.current.x));
      }}
      onLostPointerCapture={() => {
        drag.current = null;
        resize(width, true);
      }}
      onDoubleClick={() => resize(initial, true)}
      onKeyDown={(event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End", "Enter"].includes(event.key)) return;
        event.preventDefault();
        event.stopPropagation();
        const step = event.key === "ArrowLeft" ? -12 : 12;
        resize(event.key === "Home" ? min : event.key === "End" ? max :
          event.key === "Enter" ? initial : width + step * direction, true);
      }}
    >
      <div className="mx-auto h-full w-0.5 bg-violet-400/15 transition-colors group-hover:bg-violet-400 group-focus-visible:bg-violet-500 group-active:bg-violet-600" />
      <GripVertical aria-hidden className="absolute left-1/2 top-1/3 size-4 -translate-x-1/2 text-violet-400 group-hover:text-violet-600" />
    </div>
  );
}
