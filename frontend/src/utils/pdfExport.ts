/**
 * pdfExport.ts
 *
 * Central PDF generation utility for RailFlow.
 * Uses jsPDF + html2canvas to render any DOM element to a high-quality PDF.
 *
 * All document types (approval, schedule, audit) share the same rendering
 * pipeline so the output is visually consistent.
 */

import html2canvas from 'html2canvas';
import jsPDF from 'jspdf';

export interface PdfExportOptions {
  /** Downloaded filename — must end in .pdf */
  filename: string;
  /** Page orientation (default: portrait) */
  orientation?: 'portrait' | 'landscape';
  /** Scale factor for canvas render quality (default: 2 for retina) */
  scale?: number;
  /** Whether to add page numbers in the footer (default: true) */
  pageNumbers?: boolean;
  /** Whether to add a light "RAILFLOW / IR" watermark (default: false) */
  watermark?: boolean;
}

/**
 * Render a DOM element to a multi-page PDF and trigger browser download.
 *
 * @param element  The HTML element to capture (must be in the DOM and visible)
 * @param options  PDF configuration
 */
export async function exportElementToPdf(
  element: HTMLElement,
  options: PdfExportOptions,
): Promise<void> {
  const {
    filename,
    orientation = 'portrait',
    scale = 2,
    pageNumbers = true,
    watermark = false,
  } = options;

  // ── 1. Temporarily make element visible & styled for capture ──────────────
  const prevDisplay = element.style.display;
  const prevPosition = element.style.position;
  const prevLeft = element.style.left;
  const prevTop = element.style.top;
  const prevWidth = element.style.width;
  const prevZIndex = element.style.zIndex;

  element.style.display = 'block';
  element.style.position = 'fixed';
  element.style.left = '-9999px';
  element.style.top = '0';
  element.style.width = orientation === 'landscape' ? '1123px' : '794px'; // A4 px at 96dpi
  element.style.zIndex = '-1';

  // Allow browser to re-paint at the new size
  await new Promise(r => setTimeout(r, 120));

  try {
    // ── 2. Capture to canvas ───────────────────────────────────────────────
    const canvas = await html2canvas(element, {
      scale,
      useCORS: true,
      backgroundColor: '#ffffff',
      logging: false,
      allowTaint: true,
    });

    // ── 3. Build jsPDF document ────────────────────────────────────────────
    const pageW_mm = orientation === 'landscape' ? 297 : 210;  // A4
    const pageH_mm = orientation === 'landscape' ? 210 : 297;

    const pdf = new jsPDF({
      orientation,
      unit: 'mm',
      format: 'a4',
      compress: true,
    });

    const imgW_mm = pageW_mm;
    const imgH_mm = (canvas.height / canvas.width) * imgW_mm;
    const pageContentH = pageH_mm - (pageNumbers ? 12 : 8); // leave footer room

    let yOffset = 0;
    let pageIndex = 0;

    while (yOffset < imgH_mm) {
      if (pageIndex > 0) pdf.addPage();

      // ── 4. Optional watermark ────────────────────────────────────────────
      if (watermark) {
        pdf.setTextColor(230, 230, 230);
        pdf.setFontSize(60);
        pdf.setFont('helvetica', 'bold');
        pdf.text('RAILFLOW', pageW_mm / 2, pageH_mm / 2, {
          align: 'center',
          angle: 45,
        });
      }

      // ── 5. Slice canvas vertically ────────────────────────────────────────
      const srcY_px = (yOffset / imgH_mm) * canvas.height;
      const sliceH_px = Math.min(
        (pageContentH / imgH_mm) * canvas.height,
        canvas.height - srcY_px,
      );

      const sliceCanvas = document.createElement('canvas');
      sliceCanvas.width = canvas.width;
      sliceCanvas.height = sliceH_px;
      const ctx = sliceCanvas.getContext('2d')!;
      ctx.drawImage(canvas, 0, -srcY_px);

      const sliceDataUrl = sliceCanvas.toDataURL('image/jpeg', 0.95);
      const sliceH_mm = (sliceH_px / canvas.height) * imgH_mm;

      pdf.addImage(sliceDataUrl, 'JPEG', 0, 0, imgW_mm, sliceH_mm);

      // ── 6. Page number footer ─────────────────────────────────────────────
      if (pageNumbers) {
        pdf.setTextColor(150, 150, 150);
        pdf.setFontSize(7);
        pdf.setFont('helvetica', 'normal');
        pdf.text(
          `Page ${pageIndex + 1}  ·  RailFlow AI Block Planner  ·  Central Railway`,
          pageW_mm / 2,
          pageH_mm - 5,
          { align: 'center' },
        );
        // Thin separator line above footer
        pdf.setDrawColor(200, 200, 200);
        pdf.setLineWidth(0.2);
        pdf.line(10, pageH_mm - 9, pageW_mm - 10, pageH_mm - 9);
      }

      yOffset += pageContentH;
      pageIndex++;
    }

    pdf.save(filename);
  } finally {
    // ── 7. Restore element visibility ─────────────────────────────────────
    element.style.display = prevDisplay;
    element.style.position = prevPosition;
    element.style.left = prevLeft;
    element.style.top = prevTop;
    element.style.width = prevWidth;
    element.style.zIndex = prevZIndex;
  }
}

/**
 * Convenience: export the Railway Official Circular print view to PDF.
 * Looks up element by its class name set in OfficialCircularPrintView.
 */
export async function exportOfficialCircularToPdf(filename = 'IR_Joint_Block_Sanction.pdf') {
  const el = document.querySelector<HTMLElement>('.railflow-print-circular');
  if (!el) throw new Error('Official circular element not found in DOM');
  await exportElementToPdf(el, {
    filename,
    orientation: 'landscape',
    scale: 2,
    pageNumbers: true,
    watermark: false,
  });
}

/**
 * Convenience: export the per-block approval document to PDF.
 * Looks up element by id="railflow-approval-pdf-<blockId>".
 */
export async function exportApprovalDocToPdf(blockId: string) {
  const el = document.getElementById(`railflow-approval-pdf-${blockId}`);
  if (!el) throw new Error(`Approval PDF element for ${blockId} not found`);
  await exportElementToPdf(el, {
    filename: `${blockId}_approval.pdf`,
    orientation: 'portrait',
    scale: 2,
    pageNumbers: true,
    watermark: false,
  });
}
