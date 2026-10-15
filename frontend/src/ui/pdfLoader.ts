/** Loads an original file for the viewer: PDFs through PDF.js, images as object URLs. */
import { getDocument, GlobalWorkerOptions } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = workerUrl;

/** Device pixels per CSS pixel the page is rendered at, so text stays crisp when zoomed. */
const RENDER_SCALE = 2;

export type LoadedFile =
  | {
      kind: "pdf";
      pageCount: number;
      /** Render one page (1-based) into the canvas; resolves to the page rotation. */
      render: (page: number, canvas: HTMLCanvasElement) => Promise<number>;
      close: () => void;
    }
  | { kind: "image"; url: string; close: () => void };

export async function loadFile(url: string): Promise<LoadedFile> {
  const response = await fetch(url, { credentials: "same-origin" });
  if (!response.ok) throw new Error(`file ${response.status}`);
  const type = response.headers.get("content-type") ?? "";
  if (!type.includes("pdf")) {
    const objectUrl = URL.createObjectURL(await response.blob());
    return { kind: "image", url: objectUrl, close: () => URL.revokeObjectURL(objectUrl) };
  }
  const task = getDocument({ data: new Uint8Array(await response.arrayBuffer()) });
  const pdf = await task.promise;
  return {
    kind: "pdf",
    pageCount: pdf.numPages,
    render: async (number, canvas) => {
      const page = await pdf.getPage(number);
      const viewport = page.getViewport({ scale: RENDER_SCALE });
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      await page.render({ canvas, viewport }).promise;
      return page.rotate;
    },
    close: () => void task.destroy(),
  };
}
