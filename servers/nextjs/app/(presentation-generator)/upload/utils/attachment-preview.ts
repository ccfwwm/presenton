import { fileExtension, getFileCategory } from "./attachments";

export type PreviewSheet = { name: string; rows: string[][] };
type AttachmentPreview = { image: Blob } | { text: string } | { sheets: PreviewSheet[] } | null;

function workbookPreview(file: File, signal: AbortSignal) {
  return new Promise<AttachmentPreview>((resolve) => {
    const worker = new Worker(new URL("./workbook.worker.ts", import.meta.url), { type: "module" });
    const cancel = () => finish([]);
    function finish(sheets: PreviewSheet[]) {
      signal.removeEventListener("abort", cancel);
      worker.terminate();
      resolve(sheets.length ? { sheets } : null);
    }
    signal.addEventListener("abort", cancel, { once: true });
    worker.onmessage = (event) => finish(event.data);
    worker.onerror = cancel;
    worker.postMessage(file);
  });
}

async function pdfCover(file: File, signal: AbortSignal): Promise<AttachmentPreview> {
  const pdf = await import("pdfjs-dist");
  signal.throwIfAborted();
  pdf.GlobalWorkerOptions.workerSrc = new URL(
    "pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url,
  ).toString();
  const url = URL.createObjectURL(file);
  const task = pdf.getDocument({ url, useWasm: false });
  const cancel = () => { void task.destroy(); };
  signal.addEventListener("abort", cancel, { once: true });
  try {
    const doc = await task.promise;
    const page = await doc.getPage(1);
    const { width, height } = page.getViewport({ scale: 1 });
    const viewport = page.getViewport({ scale: 1200 / Math.max(width, height) });
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    await page.render({ canvas, viewport }).promise;
    const image = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    return image && { image };
  } finally {
    signal.removeEventListener("abort", cancel);
    URL.revokeObjectURL(url);
    if (!task.destroyed) await task.destroy();
  }
}

// Inspect only the package cover or a text part, never extract the archive to disk.
async function officeCover(file: File, signal: AbortSignal): Promise<AttachmentPreview> {
  const { BlobReader, BlobWriter, TextWriter, ZipReader } = await import("@zip.js/zip.js/index-native.js");
  signal.throwIfAborted();
  const reader = new ZipReader(new BlobReader(file), { useWebWorkers: false, signal });
  try {
    let source;
    for await (const entry of reader.getEntriesGenerator()) {
      // Skip oversized embedded previews without affecting the original upload.
      if (entry.directory || entry.encrypted || entry.uncompressedSize > 4 * 1024 * 1024) continue;
      if (/^(docProps|Thumbnails)\/thumbnail\.(png|jpe?g)$/i.test(entry.filename)) {
        const mime = /\.png$/i.test(entry.filename) ? "image/png" : "image/jpeg";
        return { image: await entry.getData(new BlobWriter(mime)) };
      }
      if (/^(word\/document|ppt\/slides\/slide1|content)\.xml$/.test(entry.filename)) {
        source = entry;
      }
    }
    if (!source) return null;
    const xml = await source.getData(new TextWriter());
    if (/<!DOCTYPE/i.test(xml)) return null;
    const doc = new DOMParser().parseFromString(xml, "application/xml");
    const lines = doc.getElementsByTagNameNS("*", "p");
    let text = "";
    for (const line of lines) {
      if (text.length >= 16384) break;
      const content = line.textContent?.trim();
      if (content) text += content + "\n";
    }
    return text ? { text } : null;
  } finally {
    await reader.close();
  }
}

export async function getAttachmentPreview(file: File, signal: AbortSignal): Promise<AttachmentPreview> {
  const ext = fileExtension(file.name);
  const category = getFileCategory(file);
  if (category === "image" || (category === "other" && file.type.startsWith("image/"))) return { image: file };
  if (category === "pdf") return pdfCover(file, signal);
  if (category === "spreadsheet") return workbookPreview(file, signal);
  if (category === "text") {
    const text = await file.slice(0, 16384).text();
    return text.trim() ? { text } : null;
  }
  if ([".docx", ".docm", ".pptx", ".pptm", ".odt", ".odp"].includes(ext)) {
    return officeCover(file, signal);
  }
  return null;
}
