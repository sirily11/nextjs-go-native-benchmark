package route

import (
	"bytes"
	"fmt"
	"image"
	"image/draw"
	"image/jpeg"
	"image/png"
	"io"
	"math"
	"net/http"
	"strconv"
	"time"
)

func clampInt(v, minVal, maxVal int) int {
	if v < minVal {
		return minVal
	}
	if v > maxVal {
		return maxVal
	}
	return v
}

func clampByte(v int) uint8 {
	if v <= 0 {
		return 0
	}
	if v >= 255 {
		return 255
	}
	return uint8(v)
}

func parseQueryInt(r *http.Request, key string, def, minVal, maxVal int) int {
	raw := r.URL.Query().Get(key)
	if raw == "" {
		return def
	}
	v, err := strconv.Atoi(raw)
	if err != nil {
		return def
	}
	return clampInt(v, minVal, maxVal)
}

func toNRGBA(img image.Image) *image.NRGBA {
	if nrgba, ok := img.(*image.NRGBA); ok {
		return nrgba
	}
	b := img.Bounds()
	dst := image.NewNRGBA(image.Rect(0, 0, b.Dx(), b.Dy()))
	draw.Draw(dst, dst.Bounds(), img, b.Min, draw.Src)
	return dst
}

func bilinearResize(src []uint8, srcW, srcH, dstW, dstH int) []uint8 {
	dst := make([]uint8, dstW*dstH*4)
	scaleX := float64(srcW) / float64(dstW)
	scaleY := float64(srcH) / float64(dstH)
	maxSrcX := srcW - 1
	maxSrcY := srcH - 1

	for dy := 0; dy < dstH; dy++ {
		sy := (float64(dy)+0.5)*scaleY - 0.5
		if sy < 0 {
			sy = 0
		}
		if sy > float64(maxSrcY) {
			sy = float64(maxSrcY)
		}
		y0 := int(math.Floor(sy))
		y1 := y0 + 1
		if y1 > maxSrcY {
			y1 = maxSrcY
		}
		fy := sy - float64(y0)
		fy1 := 1.0 - fy

		row0 := y0 * srcW
		row1 := y1 * srcW
		dstRow := dy * dstW

		for dx := 0; dx < dstW; dx++ {
			sx := (float64(dx)+0.5)*scaleX - 0.5
			if sx < 0 {
				sx = 0
			}
			if sx > float64(maxSrcX) {
				sx = float64(maxSrcX)
			}
			x0 := int(math.Floor(sx))
			x1 := x0 + 1
			if x1 > maxSrcX {
				x1 = maxSrcX
			}
			fx := sx - float64(x0)
			fx1 := 1.0 - fx

			w00 := fx1 * fy1
			w10 := fx * fy1
			w01 := fx1 * fy
			w11 := fx * fy

			i00 := (row0 + x0) * 4
			i10 := (row0 + x1) * 4
			i01 := (row1 + x0) * 4
			i11 := (row1 + x1) * 4
			di := (dstRow + dx) * 4

			dst[di] = clampByte(int(math.Round(float64(src[i00])*w00 + float64(src[i10])*w10 + float64(src[i01])*w01 + float64(src[i11])*w11)))
			dst[di+1] = clampByte(int(math.Round(float64(src[i00+1])*w00 + float64(src[i10+1])*w10 + float64(src[i01+1])*w01 + float64(src[i11+1])*w11)))
			dst[di+2] = clampByte(int(math.Round(float64(src[i00+2])*w00 + float64(src[i10+2])*w10 + float64(src[i01+2])*w01 + float64(src[i11+2])*w11)))
			dst[di+3] = 255
		}
	}
	return dst
}

func gaussianBlur3x3(src []uint8, w, h int) []uint8 {
	dst := make([]uint8, len(src))
	for y := 0; y < h; y++ {
		ym1 := y - 1
		if ym1 < 0 {
			ym1 = 0
		}
		yp1 := y + 1
		if yp1 >= h {
			yp1 = h - 1
		}
		r0 := ym1 * w
		r1 := y * w
		r2 := yp1 * w

		for x := 0; x < w; x++ {
			xm1 := x - 1
			if xm1 < 0 {
				xm1 = 0
			}
			xp1 := x + 1
			if xp1 >= w {
				xp1 = w - 1
			}

			i00 := (r0 + xm1) * 4
			i01 := (r0 + x) * 4
			i02 := (r0 + xp1) * 4
			i10 := (r1 + xm1) * 4
			i11 := (r1 + x) * 4
			i12 := (r1 + xp1) * 4
			i20 := (r2 + xm1) * 4
			i21 := (r2 + x) * 4
			i22 := (r2 + xp1) * 4

			dst[i11] = uint8((int(src[i00]) + int(src[i01])<<1 + int(src[i02]) +
				int(src[i10])<<1 + int(src[i11])<<2 + int(src[i12])<<1 +
				int(src[i20]) + int(src[i21])<<1 + int(src[i22]) + 8) >> 4)
			dst[i11+1] = uint8((int(src[i00+1]) + int(src[i01+1])<<1 + int(src[i02+1]) +
				int(src[i10+1])<<1 + int(src[i11+1])<<2 + int(src[i12+1])<<1 +
				int(src[i20+1]) + int(src[i21+1])<<1 + int(src[i22+1]) + 8) >> 4)
			dst[i11+2] = uint8((int(src[i00+2]) + int(src[i01+2])<<1 + int(src[i02+2]) +
				int(src[i10+2])<<1 + int(src[i11+2])<<2 + int(src[i12+2])<<1 +
				int(src[i20+2]) + int(src[i21+2])<<1 + int(src[i22+2]) + 8) >> 4)
			dst[i11+3] = 255
		}
	}
	return dst
}

func adjustContrast(buf []uint8) {
	for i := 0; i < len(buf); i += 4 {
		buf[i] = clampByte(int(math.Round((float64(buf[i])-128.0)*1.15 + 128.0)))
		buf[i+1] = clampByte(int(math.Round((float64(buf[i+1])-128.0)*1.15 + 128.0)))
		buf[i+2] = clampByte(int(math.Round((float64(buf[i+2])-128.0)*1.15 + 128.0)))
	}
}

func POST(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	targetW := parseQueryInt(r, "width", 480, 16, 2048)
	targetH := parseQueryInt(r, "height", 360, 16, 2048)
	quality := parseQueryInt(r, "quality", 80, 1, 100)
	blurPasses := parseQueryInt(r, "blur", 2, 0, 5)

	body, err := io.ReadAll(io.LimitReader(r.Body, 25<<20))
	if err != nil || len(body) == 0 {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"error":"empty image body"}`))
		return
	}

	img, err := png.Decode(bytes.NewReader(body))
	if err != nil {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"error":"invalid png image"}`))
		return
	}

	nrgba := toNRGBA(img)
	srcW := nrgba.Bounds().Dx()
	srcH := nrgba.Bounds().Dy()

	pixels := bilinearResize(nrgba.Pix, srcW, srcH, targetW, targetH)
	for p := 0; p < blurPasses; p++ {
		pixels = gaussianBlur3x3(pixels, targetW, targetH)
	}
	adjustContrast(pixels)

	outImg := &image.NRGBA{
		Pix:    pixels,
		Stride: targetW * 4,
		Rect:   image.Rect(0, 0, targetW, targetH),
	}

	var outBuf bytes.Buffer
	if err := jpeg.Encode(&outBuf, outImg, &jpeg.Options{Quality: quality}); err != nil {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte(`{"error":"jpeg encode failed"}`))
		return
	}

	elapsedMs := float64(time.Since(start).Microseconds()) / 1000.0
	w.Header().Set("Content-Type", "image/jpeg")
	w.Header().Set("X-Runtime", "go")
	w.Header().Set("X-Source-Size", fmt.Sprintf("%dx%d", srcW, srcH))
	w.Header().Set("X-Target-Size", fmt.Sprintf("%dx%d", targetW, targetH))
	w.Header().Set("X-Process-Ms", fmt.Sprintf("%.2f", elapsedMs))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(outBuf.Bytes())
}
