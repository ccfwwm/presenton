"use client";

import Image from "next/image";

import { useEffect, useMemo, useState, type ChangeEvent, type ClipboardEvent, type DragEvent, type ReactNode } from "react";
import { File as FileIcon, FileUp, X, ZoomIn } from "lucide-react";
import { useTranslations } from "next-intl";

import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { notify } from "@/components/ui/sonner";
import { cn } from "@/lib/utils";

import { mergeAttachments, withUniqueFilenames } from "../utils/attachments";

interface SupportingDocProps {
  children: ReactNode;
  files: File[];
  onFilesChange: (files: File[]) => void;
  onSubmit: () => void;
  disabled?: boolean;
  multiple?: boolean;
}

const MAX_SUPPORTED_FILES = 8;
const IMAGE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".webp"];
const ALLOWED_EXTENSIONS = [
  ".pdf", ".txt", ".doc", ".docx", ".docm", ".odt", ".rtf",
  ".ppt", ".pptx", ".pptm", ".odp", ".xls", ".xlsx", ".xlsm",
  ".ods", ".csv", ".tsv", ...IMAGE_EXTENSIONS,
];
const ACCEPT = ALLOWED_EXTENSIONS.join(",");

function readFiles(data: DataTransfer) {
  if (data.files.length) return Array.from(data.files);
  return Array.from(data.items)
    .filter((item) => item.kind === "file")
    .map((item) => item.getAsFile())
    .filter((file): file is File => file !== null);
}

function AttachmentItem({ file, name, disabled, onRemove }: {
  file: File;
  name: string;
  disabled: boolean;
  onRemove: () => void;
}) {
  const t = useTranslations("upload.attachments");
  const [preview, setPreview] = useState<string>();

  useEffect(() => {
    if (!IMAGE_EXTENSIONS.some((ext) => file.name.toLowerCase().endsWith(ext))) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return (
    <li
      data-testid="attached-file-item"
      className={preview
        ? "relative h-[72px] w-[72px] shrink-0"
        : "inline-flex h-[30px] max-w-full items-center gap-2 rounded-md border border-[#EDEEEF] bg-[#F6F6F9] px-2 font-manrope text-[11px] text-[#333333]"}
    >
      {preview ? (
        <Dialog>
          <DialogTrigger asChild>
            <button
              type="button"
              title={name}
              aria-label={t("previewAria", { name })}
              className="group relative block h-full w-full cursor-zoom-in overflow-hidden rounded-xl border border-black/10 bg-zinc-100 focus-visible:ring-2 focus-visible:ring-violet-500 dark:border-white/15 dark:bg-zinc-800"
            >
              <span className="sr-only">{name}</span>
              <img
                src={preview}
                alt=""
                draggable={false}
                onError={() => setPreview(undefined)}
                className="h-full w-full object-cover"
              />
              <span className="absolute inset-0 grid place-items-center bg-black/30 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                <ZoomIn className="h-5 w-5" aria-hidden="true" />
              </span>
            </button>
          </DialogTrigger>
          <DialogContent
            aria-describedby={undefined}
            overlayClassName="bg-black/70"
            className="flex w-max min-w-[min(16rem,92vw)] max-w-[92vw] flex-col gap-0 overflow-hidden rounded-xl border-0 bg-white p-0 text-zinc-900 dark:text-zinc-100 sm:rounded-xl"
          >
            <DialogTitle className="absolute inset-x-4 top-3 truncate pe-8 text-sm leading-6" title={name}>
              {name}
            </DialogTitle>
            <img
              src={preview}
              alt={name}
              draggable={false}
              className="mt-12 max-h-[calc(90dvh-3rem)] max-w-full self-center object-contain"
            />
          </DialogContent>
        </Dialog>
      ) : (
        <>
          <FileIcon className="h-3.5 w-3.5 shrink-0 text-[#7A5AF8]" />
          <span className="max-w-[180px] truncate" title={name}>{name}</span>
        </>
      )}
      <button
        type="button"
        disabled={disabled}
        onClick={onRemove}
        aria-label={t("removeAria", { name })}
        data-testid="remove-file-button"
        className={cn(
          "rounded-full focus-visible:ring-2 focus-visible:ring-violet-500",
          preview
            ? "absolute end-1 top-1 grid h-5 w-5 place-items-center bg-black/65 text-white hover:bg-black/90"
            : "text-[#777777] hover:bg-[#E6E6E9] hover:text-[#191919] dark:text-zinc-300 dark:hover:bg-zinc-700 dark:hover:text-white",
        )}
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </li>
  );
}

export default function SupportingDoc({
  children,
  files,
  onFilesChange,
  onSubmit,
  disabled = false,
  multiple = true,
}: SupportingDocProps) {
  const t = useTranslations("upload.attachments");
  const [dragging, setDragging] = useState(false);
  const displayFiles = useMemo(() => withUniqueFilenames(files), [files]);
  const addFiles = (candidates: File[]) => {
    if (disabled) return;
    const allowed = candidates.filter(isAllowedFile);
    const rejected = candidates.length - allowed.length;
    if (rejected > 0) {
      notify.error(
        t("unsupportedTitle"),
        t("unsupportedBody"),
      );
    }

    const { files: next, added, duplicates, dropped } = mergeAttachments(
      files,
      allowed,
      { multiple, maxFiles: MAX_SUPPORTED_FILES },
    );
    if (dropped > 0) {
      notify.warning(
        t("limitTitle"),
        t("limitBody", {
          count: multiple ? MAX_SUPPORTED_FILES : 1,
          dropped,
        }),
      );
    }
    if (duplicates > 0) {
      notify.info(t("duplicateTitle"), t("duplicateBody"));
    }
    if (added > 0) {
      notify.success(t("selectedTitle"), t("selectedBody", { count: added }));
      onFilesChange(next);
    }
  };

  const handleFilesSelected = (event: ChangeEvent<HTMLInputElement>) => {
    addFiles(Array.from(event.target.files ?? []));
    event.currentTarget.value = "";
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    const data = event.dataTransfer;
    if (!data.types.includes("Files") && !data.files.length) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = disabled ? "none" : "copy";
    setDragging(!disabled);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    setDragging(false);
    const dropped = readFiles(event.dataTransfer);
    if (!dropped.length && !event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    if (!disabled && !dropped.length) {
      notify.warning(t("unsupportedTitle"), t("unsupportedBody"));
      return;
    }
    addFiles(dropped);
  };

  const handlePaste = (event: ClipboardEvent<HTMLDivElement>) => {
    const pasted = readFiles(event.clipboardData);
    if (!pasted.length) return;
    event.preventDefault();
    addFiles(pasted.map((file) => {
      if (file.name.includes(".") || !file.type.startsWith("image/")) return file;
      return new File([file], `${file.name || "image"}.${file.type.slice(6)}`, { type: file.type });
    }));
  };

  return (
    <div
      className={cn(
        "relative flex flex-col gap-2.5 rounded-xl border border-[#3088d599] bg-white px-[10px] py-3 font-syne shadow-[0_4px_12px_rgba(0,0,0,0.04)]",
        files.length ? "min-h-[215px]" : "min-h-[174px]",
      )}
      data-testid="attachments-uploader"
      onDragEnter={handleDragOver}
      onDragOver={handleDragOver}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={handleDrop}
      onPaste={handlePaste}
    >
      {dragging && !disabled && (
        <div role="status" className="pointer-events-none absolute inset-0 z-10 flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-violet-500 bg-violet-50/95 text-sm font-medium text-violet-800 dark:bg-zinc-900/95 dark:text-violet-200">
          <FileUp aria-hidden="true" className="h-6 w-6" />
          {t("dropHere")}
        </div>
      )}
      {children}
      {files.length > 0 && (
        <ul
          className="flex flex-wrap items-center gap-2"
          data-testid="file-list"
          aria-label={t("listAria")}
        >
          {files.map((file, index) => (
            <AttachmentItem
              key={`${file.name}-${file.size}`}
              file={file}
              name={displayFiles[index].name}
              disabled={disabled}
              onRemove={() => onFilesChange(files.filter((_, fileIndex) => fileIndex !== index))}
            />
          ))}
        </ul>
      )}

      <div className="flex items-center justify-between gap-3">
        <label className={`relative inline-flex h-[34px] w-[42px] items-center justify-center rounded-full border border-[#EDEEEF] bg-white hover:bg-[#F6F6F9] focus-within:ring-2 focus-within:ring-[#7A5AF8] ${disabled ? "cursor-not-allowed opacity-50" : "motion-press cursor-pointer"}`}>
          <Image src="/generate/paperclip.svg" alt="" width={14} height={14} />
          <span className="sr-only">{files.length ? t("attachMore", { count: files.length }) : t("attach")}</span>
          <input
            type="file"
            className="absolute inset-0 w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
            accept={ACCEPT}
            multiple={multiple}
            disabled={disabled}
            onChange={handleFilesSelected}
            data-testid="file-upload-input"
          />
        </label>

        <button
          type="button"
          onClick={onSubmit}
          disabled={disabled}
          aria-label={t("generateAria")}
          className="motion-press group flex h-10 w-[60px] items-center justify-center rounded-full bg-[#7A5AF8] text-white shadow-sm hover:bg-[#6938EF] disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Image src="/generate/submit-arrow.svg" alt="" width={16} height={16} className="motion-arrow" />
        </button>
      </div>
    </div>
  );
}

function isAllowedFile(file: File) {
  const name = (file.name || "").toLowerCase();
  return ALLOWED_EXTENSIONS.some((extension) => name.endsWith(extension));
}
