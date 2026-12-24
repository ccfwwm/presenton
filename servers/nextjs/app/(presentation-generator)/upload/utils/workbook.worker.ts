import { read, utils } from "xlsx";

function decodeTable(data: ArrayBuffer) {
  const [first, second] = new Uint8Array(data);
  if (first === 255 && second === 254) return new TextDecoder("utf-16le").decode(data);
  if (first === 254 && second === 255) return new TextDecoder("utf-16be").decode(data);
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(data);
  } catch {
    return new TextDecoder("gb18030").decode(data);
  }
}

self.onmessage = async ({ data: file }: MessageEvent<File>) => {
  try {
    const text = /\.(csv|tsv)$/i.test(file.name);
    const data = await file.arrayBuffer();
    const workbook = read(text ? decodeTable(data) : data, {
      type: text ? "string" : "array",
      raw: text,
      cellHTML: false,
      cellFormula: false,
      sheetRows: 30,
      ...(text && { FS: /\.tsv$/i.test(file.name) ? "\t" : "," }),
    });
    const sheets = workbook.SheetNames.flatMap((name, index) => {
      const sheet = workbook.Sheets[name];
      if (workbook.Workbook?.Sheets?.[index]?.Hidden || !sheet?.["!ref"]) return [];
      const range = utils.decode_range(sheet["!ref"]);
      range.e.c = Math.min(range.e.c, range.s.c + 11);
      range.e.r = Math.min(range.e.r, range.s.r + 29);
      const rows = utils.sheet_to_json<string[]>(sheet, {
        header: 1, raw: false, blankrows: false, defval: "", range,
      });
      return rows.length ? [{ name, rows }] : [];
    });
    self.postMessage(sheets);
  } catch {
    self.postMessage([]);
  }
};
