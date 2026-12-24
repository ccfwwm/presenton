"use client";

import Image from "next/image";

import { useMemo, useState, type ChangeEvent, type ClipboardEvent, type DragEvent, type ReactNode } from "react";
import { File as FileIcon, FileUp, X } from "lucide-react";
import { useTranslations } from "next-intl";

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
const ALLOWED_EXTENSIONS = [
  ".pdf", ".txt", ".doc", ".docx", ".docm", ".odt", ".rtf",
  ".ppt", ".pptx", ".pptm", ".odp", ".xls", ".xlsx", ".xlsm",
  ".ods", ".csv", ".tsv", ".jpg", ".jpeg", ".png", ".gif",
  ".bmp", ".tiff", ".webp",
];
const ACCEPT = ALLOWED_EXTENSIONS.join(",");

function readFiles(data: DataTransfer) {
  if (data.files.length) return Array.from(data.files);
  return Array.from(data.items)
    .filter((item) => item.kind === "file")
    .map((item) => item.getAsFile())
    .filter((file): file is File => file !== null);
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
          {displayFiles.map((file, index) => (
            <li
              key={`${file.name}-${file.size}-${index}`}
              className="inline-flex h-[30px] max-w-full items-center gap-2 rounded-md border border-[#EDEEEF] bg-[#F6F6F9] px-2 font-manrope text-[11px] text-[#333333]"
              data-testid="attached-file-item"
            >
              <FileIcon className="h-3.5 w-3.5 shrink-0 text-[#7A5AF8]" />
              <span className="max-w-[180px] truncate" title={file.name}>
                {file.name}
              </span>
              <button
                type="button"
                disabled={disabled}
                onClick={() =>
                  onFilesChange(files.filter((_, fileIndex) => fileIndex !== index))
                }
                aria-label={t("removeAria", { name: file.name })}
                data-testid="remove-file-button"
                className="rounded-full text-[#777777] hover:bg-[#E6E6E9] hover:text-[#191919]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </li>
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
