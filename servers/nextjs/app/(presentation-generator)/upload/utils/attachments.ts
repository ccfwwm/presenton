const extensions = {
  pdf: [".pdf"],
  text: [".txt", ".md", ".markdown"],
  word: [".doc", ".docx", ".docm", ".odt", ".rtf"],
  presentation: [".ppt", ".pptx", ".pptm", ".odp"],
  spreadsheet: [".xls", ".xlsx", ".xlsm", ".ods", ".csv", ".tsv"],
  image: [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp"],
};

const categories = Object.keys(extensions) as (keyof typeof extensions)[];
export const ATTACHMENT_ACCEPT = Object.values(extensions).flat().join(",");
export const CHAT_ATTACHMENT_ACCEPT = `image/*,${ATTACHMENT_ACCEPT}`;

export function fileExtension(name: string) {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot).toLowerCase() : "";
}

export function getFileCategory(file: Pick<File, "name">) {
  const extension = fileExtension(file.name);
  return categories.find((category) => extensions[category].includes(extension)) ?? "other";
}

export function readFiles(data: DataTransfer) {
  if (data.files.length) return Array.from(data.files);
  return Array.from(data.items)
    .filter((item) => item.kind === "file")
    .map((item) => item.getAsFile())
    .filter((file): file is File => file !== null);
}

export interface AttachmentLike {
  name: string;
  size: number;
}

export interface MergeAttachmentsOptions {
  multiple: boolean;
  maxFiles: number;
}

export interface MergeAttachmentsResult<T extends AttachmentLike> {
  /** The new attachment list. */
  files: T[];
  /** How many picked files were added to the list. */
  added: number;
  /** Picked files skipped because the same file (name and size) is already attached. */
  duplicates: number;
  /** Picked files left out because the list would go past `maxFiles`. */
  dropped: number;
}

const attachmentKey = (file: AttachmentLike) => `${file.name}\u0000${file.size}`;

// Clipboard screenshots often share the name image.png. The upload endpoint
// writes the whole batch into one directory, so keep distinct names on disk.
export function withUniqueFilenames(files: File[]): File[] {
  const used = new Set<string>();
  return files.map((file) => {
    const dot = file.name.lastIndexOf(".");
    let name = file.name;
    for (let index = 2; used.has(name); index++) {
      name = `${file.name.slice(0, dot)}-${index}${file.name.slice(dot)}`;
    }
    used.add(name);
    return name === file.name ? file : new File([file], name, file);
  });
}

/**
 * Adds newly picked files to the current attachments. With `multiple`, picks
 * accumulate (a second pick appends to the first), skipping files that are
 * already attached and anything past `maxFiles`; without it, the first picked
 * file replaces the current one and the rest are dropped.
 */
export function mergeAttachments<T extends AttachmentLike>(
  current: T[],
  candidates: T[],
  { multiple, maxFiles }: MergeAttachmentsOptions,
): MergeAttachmentsResult<T> {
  if (!multiple) {
    if (candidates.length === 0) {
      return { files: current, added: 0, duplicates: 0, dropped: 0 };
    }
    return {
      files: candidates.slice(0, 1),
      added: 1,
      duplicates: 0,
      dropped: candidates.length - 1,
    };
  }

  const seen = new Set(current.map(attachmentKey));
  const files = [...current];
  let added = 0;
  let duplicates = 0;
  let dropped = 0;
  for (const candidate of candidates) {
    const key = attachmentKey(candidate);
    if (seen.has(key)) {
      duplicates += 1;
    } else if (files.length >= maxFiles) {
      dropped += 1;
    } else {
      seen.add(key);
      files.push(candidate);
      added += 1;
    }
  }
  return { files, added, duplicates, dropped };
}
