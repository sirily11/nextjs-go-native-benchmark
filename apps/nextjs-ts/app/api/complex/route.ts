import { NextRequest, NextResponse } from 'next/server';
import { PNG } from 'pngjs';
import jpeg from 'jpeg-js';

export const dynamic = 'force-dynamic';

function clampInt(v: number, min: number, max: number): number {
  if (v < min) return min;
  if (v > max) return max;
  return v;
}

function clampByte(v: number): number {
  if (v <= 0) return 0;
  if (v >= 255) return 255;
  return v | 0;
}

function bilinearResize(
  src: Uint8Array,
  srcW: number,
  srcH: number,
  dstW: number,
  dstH: number,
): Uint8Array {
  const dst = new Uint8Array(dstW * dstH * 4);
  const scaleX = srcW / dstW;
  const scaleY = srcH / dstH;
  const maxSrcX = srcW - 1;
  const maxSrcY = srcH - 1;

  for (let dy = 0; dy < dstH; dy++) {
    let sy = (dy + 0.5) * scaleY - 0.5;
    if (sy < 0) sy = 0;
    if (sy > maxSrcY) sy = maxSrcY;
    const y0 = Math.floor(sy);
    const y1 = y0 < maxSrcY ? y0 + 1 : maxSrcY;
    const fy = sy - y0;
    const fy1 = 1 - fy;

    const row0 = y0 * srcW;
    const row1 = y1 * srcW;
    const dstRow = dy * dstW;

    for (let dx = 0; dx < dstW; dx++) {
      let sx = (dx + 0.5) * scaleX - 0.5;
      if (sx < 0) sx = 0;
      if (sx > maxSrcX) sx = maxSrcX;
      const x0 = Math.floor(sx);
      const x1 = x0 < maxSrcX ? x0 + 1 : maxSrcX;
      const fx = sx - x0;
      const fx1 = 1 - fx;

      const w00 = fx1 * fy1;
      const w10 = fx * fy1;
      const w01 = fx1 * fy;
      const w11 = fx * fy;

      const i00 = (row0 + x0) * 4;
      const i10 = (row0 + x1) * 4;
      const i01 = (row1 + x0) * 4;
      const i11 = (row1 + x1) * 4;
      const di = (dstRow + dx) * 4;

      dst[di] = clampByte(
        Math.round(src[i00] * w00 + src[i10] * w10 + src[i01] * w01 + src[i11] * w11),
      );
      dst[di + 1] = clampByte(
        Math.round(
          src[i00 + 1] * w00 + src[i10 + 1] * w10 + src[i01 + 1] * w01 + src[i11 + 1] * w11,
        ),
      );
      dst[di + 2] = clampByte(
        Math.round(
          src[i00 + 2] * w00 + src[i10 + 2] * w10 + src[i01 + 2] * w01 + src[i11 + 2] * w11,
        ),
      );
      dst[di + 3] = 255;
    }
  }
  return dst;
}

function gaussianBlur3x3(src: Uint8Array, w: number, h: number): Uint8Array {
  const dst = new Uint8Array(src.length);
  for (let y = 0; y < h; y++) {
    const ym1 = y > 0 ? y - 1 : 0;
    const yp1 = y < h - 1 ? y + 1 : h - 1;
    const r0 = ym1 * w;
    const r1 = y * w;
    const r2 = yp1 * w;

    for (let x = 0; x < w; x++) {
      const xm1 = x > 0 ? x - 1 : 0;
      const xp1 = x < w - 1 ? x + 1 : w - 1;

      const i00 = (r0 + xm1) * 4;
      const i01 = (r0 + x) * 4;
      const i02 = (r0 + xp1) * 4;
      const i10 = (r1 + xm1) * 4;
      const i11 = (r1 + x) * 4;
      const i12 = (r1 + xp1) * 4;
      const i20 = (r2 + xm1) * 4;
      const i21 = (r2 + x) * 4;
      const i22 = (r2 + xp1) * 4;

      dst[i11] =
        (src[i00] +
          (src[i01] << 1) +
          src[i02] +
          (src[i10] << 1) +
          (src[i11] << 2) +
          (src[i12] << 1) +
          src[i20] +
          (src[i21] << 1) +
          src[i22] +
          8) >>
        4;
      dst[i11 + 1] =
        (src[i00 + 1] +
          (src[i01 + 1] << 1) +
          src[i02 + 1] +
          (src[i10 + 1] << 1) +
          (src[i11 + 1] << 2) +
          (src[i12 + 1] << 1) +
          src[i20 + 1] +
          (src[i21 + 1] << 1) +
          src[i22 + 1] +
          8) >>
        4;
      dst[i11 + 2] =
        (src[i00 + 2] +
          (src[i01 + 2] << 1) +
          src[i02 + 2] +
          (src[i10 + 2] << 1) +
          (src[i11 + 2] << 2) +
          (src[i12 + 2] << 1) +
          src[i20 + 2] +
          (src[i21 + 2] << 1) +
          src[i22 + 2] +
          8) >>
        4;
      dst[i11 + 3] = 255;
    }
  }
  return dst;
}

function adjustContrast(buf: Uint8Array): void {
  for (let i = 0; i < buf.length; i += 4) {
    buf[i] = clampByte(Math.round((buf[i] - 128) * 1.15 + 128));
    buf[i + 1] = clampByte(Math.round((buf[i + 1] - 128) * 1.15 + 128));
    buf[i + 2] = clampByte(Math.round((buf[i + 2] - 128) * 1.15 + 128));
  }
}

export async function POST(request: NextRequest) {
  const start = performance.now();
  const sp = request.nextUrl.searchParams;
  const targetW = clampInt(Number(sp.get('width') || 480) || 480, 16, 2048);
  const targetH = clampInt(Number(sp.get('height') || 360) || 360, 16, 2048);
  const quality = clampInt(Number(sp.get('quality') || 80) || 80, 1, 100);
  const blurPasses = clampInt(Number(sp.get('blur') ?? 2), 0, 5);

  const arrayBuf = await request.arrayBuffer();
  if (arrayBuf.byteLength === 0) {
    return NextResponse.json({ error: 'empty image body' }, { status: 400 });
  }

  let png: PNG;
  try {
    png = PNG.sync.read(Buffer.from(arrayBuf));
  } catch {
    return NextResponse.json({ error: 'invalid png image' }, { status: 400 });
  }

  let pixels = bilinearResize(png.data, png.width, png.height, targetW, targetH);
  for (let p = 0; p < blurPasses; p++) {
    pixels = gaussianBlur3x3(pixels, targetW, targetH);
  }
  adjustContrast(pixels);

  const encoded = jpeg.encode(
    {
      data: Buffer.from(pixels.buffer, pixels.byteOffset, pixels.byteLength),
      width: targetW,
      height: targetH,
    },
    quality,
  );

  const elapsedMs = (performance.now() - start).toFixed(2);
  return new NextResponse(new Uint8Array(encoded.data), {
    status: 200,
    headers: {
      'Content-Type': 'image/jpeg',
      'X-Runtime': 'ts',
      'X-Source-Size': `${png.width}x${png.height}`,
      'X-Target-Size': `${targetW}x${targetH}`,
      'X-Process-Ms': elapsedMs,
    },
  });
}
