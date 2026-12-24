"use client";

import { useEffect, useState } from "react";
import { FileCode2, FileImage, FileSpreadsheet, FileText, FileType2, Presentation, X, ZoomIn } from "lucide-react";
import { useTranslations } from "next-intl";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { fileExtension, getFileCategory } from "../utils/attachments";
import { getAttachmentPreview, type PreviewSheet } from "../utils/attachment-preview";

const formats = {
  pdf: { icon: FileText, color: "text-red-700 dark:text-red-300", tint: "bg-red-50 dark:bg-red-950/50" },
  word: { icon: FileType2, color: "text-blue-700 dark:text-blue-300", tint: "bg-blue-50 dark:bg-blue-950/50" },
  presentation: { icon: Presentation, color: "text-orange-700 dark:text-orange-300", tint: "bg-orange-50 dark:bg-orange-950/50" },
  spreadsheet: { icon: FileSpreadsheet, color: "text-emerald-700 dark:text-emerald-300", tint: "bg-emerald-50 dark:bg-emerald-950/50" },
  markdown: { icon: FileCode2, color: "text-violet-700 dark:text-violet-300", tint: "bg-violet-50 dark:bg-violet-950/50" },
  image: { icon: FileImage, color: "text-cyan-700 dark:text-cyan-300", tint: "bg-cyan-50 dark:bg-cyan-950/50" },
  text: { icon: FileText, color: "text-slate-600 dark:text-slate-300", tint: "bg-slate-100 dark:bg-slate-800" },
};

function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.ceil(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function AttachmentTile({ file, name, disabled, onRemove }: {
  file: File;
  name: string;
  disabled?: boolean;
  onRemove: () => void;
}) {
  const t = useTranslations("upload.attachments");
  const [preview, setPreview] = useState<{ url?: string; text?: string; sheets?: PreviewSheet[] } | null>();
  const category = getFileCategory(file);
  const ext = fileExtension(name);
  const isMarkdown = ext === ".md" || ext === ".markdown";
  const isImage = category === "image" || file.type.startsWith("image/");
  const { icon: Icon, color, tint } = formats[isMarkdown ? "markdown" : category === "other" ? "text" : category];
  const label = ext === ".markdown" ? "MD" : ext.slice(1).toUpperCase();
  const size = fileSize(file.size);

  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    setPreview(undefined);
    getAttachmentPreview(file, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      if (result && "image" in result) {
        url = URL.createObjectURL(result.image);
        setPreview({ url });
      } else {
        setPreview(result);
      }
    }).catch(() => {
      if (!controller.signal.aborted) setPreview(null);
    });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [file]);

  const cover = preview?.sheets ? (
    <span className="h-full w-full overflow-hidden bg-white text-[4px] leading-[8px] text-emerald-900 dark:text-emerald-100">
      {preview.sheets[0].rows.slice(0, 6).map((row, index) => (
        <span key={index} className="flex border-b border-emerald-700/15 first:bg-emerald-700 first:text-white">
          {row.slice(0, 3).map((cell, col) => (
            <span key={col} className="flex-1 truncate border-e border-emerald-700/15 px-0.5">{cell}</span>
          ))}
        </span>
      ))}
    </span>
  ) : preview?.url ? (
    <img
      src={preview.url} alt="" draggable={false}
      onError={() => setPreview(null)}
      className={cn("h-full w-full object-cover", !isImage && "object-top")}
    />
  ) : preview?.text ? (
    <span dir="auto" className="block h-full w-full overflow-hidden whitespace-pre-wrap break-words bg-white p-1 text-start font-mono text-[4px] leading-[6px] text-zinc-700 dark:text-zinc-300">
      {preview.text.slice(0, 360)}
    </span>
  ) : <Icon aria-hidden className="h-6 w-6" />;

  return (
    <div className={cn("relative h-[72px] max-w-full shrink-0 font-manrope", isImage ? "w-[72px]" : "w-[174px]")}>
      <Dialog>
        <DialogTrigger asChild>
          <button
            type="button"
            title={`${name} · ${size}`}
            aria-label={t("previewAria", { name })}
            className={cn(
              "group flex h-full w-full cursor-zoom-in items-center gap-2 overflow-hidden rounded-xl border border-black/10 text-start transition-colors hover:border-violet-400 focus-visible:ring-2 focus-visible:ring-violet-500 dark:border-white/15 dark:hover:border-violet-400",
              isImage ? "justify-center bg-zinc-100 dark:bg-zinc-800" : "bg-zinc-50/80 p-2 dark:bg-zinc-800/70",
            )}
          >
            <span className={cn(
              "relative grid shrink-0 place-items-center overflow-hidden", color,
              isImage ? "h-full w-full" : "h-[54px] w-[42px] rounded-md ring-1 ring-black/5 dark:ring-white/10",
              !isImage && tint,
            )}>
              {cover}
              <span className="absolute inset-0 grid place-items-center bg-black/30 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                <ZoomIn aria-hidden className="h-4 w-4" />
              </span>
            </span>
            {!isImage && (
              <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                <span dir="auto" className="line-clamp-2 break-all pe-4 text-xs font-semibold leading-[15px] text-zinc-800 dark:text-zinc-100">
                  {ext ? name.slice(0, -ext.length) : name}
                </span>
                <span className="flex items-center gap-1.5 text-[10px] leading-4">
                  <span className={cn("inline-flex items-center gap-0.5 font-bold", color)}>
                    <Icon className="h-3.5 w-3.5" aria-hidden />{label}
                  </span>
                  <span dir="ltr" className="whitespace-nowrap text-zinc-500 dark:text-zinc-400">{size}</span>
                </span>
              </span>
            )}
          </button>
        </DialogTrigger>
        <DialogContent
          aria-describedby={undefined}
          overlayClassName="bg-black/65"
          className={cn("flex max-h-[90dvh] flex-col gap-0 overflow-hidden rounded-xl border-0 bg-white p-0 text-zinc-900 dark:text-zinc-100 sm:rounded-xl",
            preview?.url ? "w-max min-w-[min(18rem,92vw)] max-w-[92vw]" : "w-[92vw] max-w-2xl")}
        >
          <DialogTitle className="flex items-center gap-2 border-b border-zinc-200 px-4 py-3 pe-12 text-sm leading-5 dark:border-white/10">
            <Icon aria-hidden className={cn("h-5 w-5 shrink-0", color)} />
            <span dir="auto" className="min-w-0 break-all">{name}</span>
            <span dir="ltr" className="shrink-0 text-xs font-normal text-zinc-500 dark:text-zinc-400">{size}</span>
          </DialogTitle>
          {preview?.url ? (
            <img src={preview.url} alt={name} draggable={false} className="min-h-0 max-w-full self-center object-contain" />
          ) : preview?.sheets ? (
            <WorkbookPreview sheets={preview.sheets} />
          ) : preview?.text ? (
            <pre dir="auto" tabIndex={0} className="overflow-auto whitespace-pre-wrap break-words p-5 text-sm leading-6">{preview.text}</pre>
          ) : (
            <div className="grid justify-items-center gap-3 p-10 text-sm text-zinc-500 dark:text-zinc-400" role="status">
              <Icon aria-hidden className={cn("h-12 w-12", color, preview === undefined && "motion-safe:animate-pulse")} />
              {preview === null && t("noPreview")}
            </div>
          )}
        </DialogContent>
      </Dialog>
      <button
        type="button" disabled={disabled} onClick={onRemove}
        aria-label={t("removeAria", { name })} data-testid="remove-file-button"
        className={cn(
          "absolute end-1 top-1 grid h-5 w-5 place-items-center rounded-full transition-colors focus-visible:ring-2 focus-visible:ring-violet-500 disabled:opacity-50",
          isImage ? "bg-black/65 text-white hover:bg-black/90" : "text-zinc-500 hover:bg-zinc-200 hover:text-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-700",
        )}
      >
        <X aria-hidden className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

function WorkbookPreview({ sheets }: { sheets: PreviewSheet[] }) {
  const [index, setIndex] = useState(0);
  const t = useTranslations("upload.attachments");
  return (
    <>
      <div className="flex shrink-0 gap-1 overflow-x-auto px-3 pt-3 text-xs">
        {sheets.map(({ name }, i) => (
          <button key={name} type="button" aria-pressed={index === i} onClick={() => setIndex(i)}
            className="shrink-0 rounded-md px-3 py-1.5 hover:bg-emerald-500/10 aria-pressed:bg-emerald-700 aria-pressed:text-white">
            {name}
          </button>
        ))}
      </div>
      <div key={index} tabIndex={0} className="m-3 overflow-auto rounded-lg border border-zinc-200 dark:border-white/10">
        <table className="w-full border-collapse text-start text-xs tabular-nums">
          <tbody>
            {sheets[index].rows.map((row, i) => (
              <tr key={i} className="even:bg-zinc-500/5 first:sticky first:top-0 first:bg-emerald-700 first:font-semibold first:text-white">
                {row.map((cell, j) => (
                  <td key={j} className="max-w-64 whitespace-pre-wrap break-words border-e border-zinc-400/15 px-3 py-2 [overflow-wrap:anywhere]">{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="px-4 pb-3 text-xs text-zinc-500 dark:text-zinc-400">{t("tableExcerpt")}</p>
    </>
  );
}
