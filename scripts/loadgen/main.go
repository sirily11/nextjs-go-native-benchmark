package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"image"
	"image/color"
	"image/png"
	"io"
	"math"
	"net"
	"net/http"
	"os"
	"sort"
	"sync"
	"sync/atomic"
	"time"
)

type latencySummary struct {
	Min  float64 `json:"min"`
	Mean float64 `json:"mean"`
	P50  float64 `json:"p50"`
	P90  float64 `json:"p90"`
	P95  float64 `json:"p95"`
	P99  float64 `json:"p99"`
	Max  float64 `json:"max"`
}

type benchResult struct {
	URL             string         `json:"url"`
	Mode            string         `json:"mode"`
	Concurrency     int            `json:"concurrency"`
	DurationSec     float64        `json:"duration_sec"`
	TotalRequests   int64          `json:"total_requests"`
	SuccessRequests int64          `json:"success_requests"`
	ErrorRequests   int64          `json:"error_requests"`
	TimeoutRequests int64          `json:"timeout_requests"`
	ErrorRatePct    float64        `json:"error_rate_pct"`
	RPS             float64        `json:"rps"`
	SuccessRPS      float64        `json:"success_rps"`
	BytesRead       int64          `json:"bytes_read"`
	ThroughputMBS   float64        `json:"throughput_mb_s"`
	LatencyMS       latencySummary `json:"latency_ms"`
	StatusCodes     map[string]int `json:"status_codes"`
}

func generateMediumPayload(itemCount int) []byte {
	type item struct {
		ID       string   `json:"id"`
		Category string   `json:"category"`
		Price    float64  `json:"price"`
		Quantity int      `json:"quantity"`
		Rating   float64  `json:"rating"`
		Tags     []string `json:"tags"`
	}
	categories := []string{"electronics", "books", "home", "sports", "fashion", "toys", "garden", "automotive"}
	tagsPool := [][]string{
		{"featured", "sale"},
		{"new", "trending"},
		{"bestseller"},
		{"limited", "eco"},
	}

	items := make([]item, itemCount)
	for i := 0; i < itemCount; i++ {
		items[i] = item{
			ID:       fmt.Sprintf("item-%04d", i+1),
			Category: categories[i%len(categories)],
			Price:    math.Round((9.99+float64((i*37)%500)*0.73)*100) / 100,
			Quantity: 1 + (i*13)%15,
			Rating:   math.Round((2.5+float64((i*17)%25)*0.1)*10) / 10,
			Tags:     tagsPool[i%len(tagsPool)],
		}
	}
	payload := map[string]any{
		"seed":  42,
		"items": items,
	}
	b, _ := json.Marshal(payload)
	return b
}

func generateTestPNG(width, height int) []byte {
	img := image.NewNRGBA(image.Rect(0, 0, width, height))
	for y := 0; y < height; y++ {
		for x := 0; x < width; x++ {
			fx := float64(x) / float64(width)
			fy := float64(y) / float64(height)
			r := uint8(127.5 + 127.5*math.Sin(fx*12.0+fy*4.0))
			g := uint8(127.5 + 127.5*math.Cos(fy*10.0-fx*6.0))
			b := uint8(127.5 + 127.5*math.Sin((fx+fy)*8.0))
			if ((x/32)+(y/32))%2 == 0 {
				r = uint8((int(r) + 40) % 256)
			}
			img.SetNRGBA(x, y, color.NRGBA{R: r, G: g, B: b, A: 255})
		}
	}
	var buf bytes.Buffer
	enc := png.Encoder{CompressionLevel: png.BestSpeed}
	_ = enc.Encode(&buf, img)
	return buf.Bytes()
}

func percentile(sorted []float64, p float64) float64 {
	if len(sorted) == 0 {
		return 0
	}
	idx := int(math.Ceil((p/100.0)*float64(len(sorted)))) - 1
	if idx < 0 {
		idx = 0
	}
	if idx >= len(sorted) {
		idx = len(sorted) - 1
	}
	return sorted[idx]
}

func round3(v float64) float64 {
	return math.Round(v*1000) / 1000
}

func main() {
	urlStr := flag.String("url", "", "target URL")
	mode := flag.String("mode", "simple", "benchmark mode: simple, medium, complex")
	concurrency := flag.Int("concurrency", 10, "number of concurrent workers")
	duration := flag.Duration("duration", 10*time.Second, "measurement duration")
	warmup := flag.Duration("warmup", 1*time.Second, "warmup duration before recording")
	timeout := flag.Duration("timeout", 10*time.Second, "per-request timeout")
	imgWidth := flag.Int("img-width", 800, "source PNG width for complex mode")
	imgHeight := flag.Int("img-height", 600, "source PNG height for complex mode")
	mediumItems := flag.Int("medium-items", 250, "number of JSON items for medium mode")
	flag.Parse()

	if *urlStr == "" {
		fmt.Fprintln(os.Stderr, "-url is required")
		os.Exit(1)
	}

	var method string
	var contentType string
	var bodyBytes []byte

	switch *mode {
	case "simple":
		method = http.MethodGet
	case "medium":
		method = http.MethodPost
		contentType = "application/json"
		bodyBytes = generateMediumPayload(*mediumItems)
	case "complex":
		method = http.MethodPost
		contentType = "image/png"
		bodyBytes = generateTestPNG(*imgWidth, *imgHeight)
	default:
		fmt.Fprintf(os.Stderr, "unknown mode: %s\n", *mode)
		os.Exit(1)
	}

	maxConns := *concurrency + 64
	if maxConns < 128 {
		maxConns = 128
	}
	transport := &http.Transport{
		DialContext: (&net.Dialer{
			Timeout:   5 * time.Second,
			KeepAlive: 30 * time.Second,
		}).DialContext,
		MaxIdleConns:        maxConns,
		MaxIdleConnsPerHost: maxConns,
		MaxConnsPerHost:     maxConns,
		IdleConnTimeout:     60 * time.Second,
		DisableCompression:  false,
	}
	client := &http.Client{
		Transport: transport,
		Timeout:   *timeout,
	}

	doRequest := func(ctx context.Context) (int, int64, time.Duration, bool, error) {
		var bodyReader io.Reader
		if len(bodyBytes) > 0 {
			bodyReader = bytes.NewReader(bodyBytes)
		}
		req, err := http.NewRequestWithContext(ctx, method, *urlStr, bodyReader)
		if err != nil {
			return 0, 0, 0, false, err
		}
		if contentType != "" {
			req.Header.Set("Content-Type", contentType)
		}

		t0 := time.Now()
		resp, err := client.Do(req)
		elapsed := time.Since(t0)
		if err != nil {
			isTimeout := errors.Is(err, context.DeadlineExceeded) || os.IsTimeout(err)
			if netErr, ok := err.(net.Error); ok && netErr.Timeout() {
				isTimeout = true
			}
			return 0, 0, elapsed, isTimeout, err
		}

		data, readErr := io.ReadAll(resp.Body)
		resp.Body.Close()
		if readErr != nil {
			return resp.StatusCode, int64(len(data)), elapsed, false, readErr
		}

		if resp.StatusCode == http.StatusOK && *mode == "complex" {
			if len(data) < 2 || data[0] != 0xFF || data[1] != 0xD8 {
				return resp.StatusCode, int64(len(data)), elapsed, false, fmt.Errorf("invalid jpeg response")
			}
		}
		return resp.StatusCode, int64(len(data)), elapsed, false, nil
	}

	// Warmup phase
	if *warmup > 0 {
		warmCtx, warmCancel := context.WithTimeout(context.Background(), *warmup)
		warmWorkers := *concurrency
		if warmWorkers > 16 {
			warmWorkers = 16
		}
		var wg sync.WaitGroup
		for i := 0; i < warmWorkers; i++ {
			wg.Add(1)
			go func() {
				defer wg.Done()
				for warmCtx.Err() == nil {
					_, _, _, _, _ = doRequest(warmCtx)
				}
			}()
		}
		wg.Wait()
		warmCancel()
	}

	// Measurement phase
	var totalReqs atomic.Int64
	var successReqs atomic.Int64
	var errorReqs atomic.Int64
	var timeoutReqs atomic.Int64
	var bytesRead atomic.Int64

	type workerData struct {
		latencies []float64
		statuses  map[int]int
	}
	workers := make([]workerData, *concurrency)
	for i := range workers {
		workers[i] = workerData{
			latencies: make([]float64, 0, 256),
			statuses:  make(map[int]int, 4),
		}
	}

	measureStart := time.Now()
	deadline := measureStart.Add(*duration)
	var wg sync.WaitGroup

	for i := 0; i < *concurrency; i++ {
		wg.Add(1)
		go func(idx int) {
			defer wg.Done()
			wd := &workers[idx]
			for time.Now().Before(deadline) {
				remaining := time.Until(deadline)
				reqTimeout := *timeout
				if remaining > 0 && remaining < reqTimeout {
					// allow in-flight requests up to min(timeout, remaining+2s)
					reqTimeout = remaining + 2*time.Second
					if reqTimeout > *timeout {
						reqTimeout = *timeout
					}
				}
				ctx, cancel := context.WithTimeout(context.Background(), reqTimeout)
				code, nBytes, elapsed, isTimeout, err := doRequest(ctx)
				cancel()

				if time.Now().After(deadline.Add(2*time.Second)) && err != nil {
					break
				}

				totalReqs.Add(1)
				bytesRead.Add(nBytes)
				if err == nil && code >= 200 && code < 300 {
					successReqs.Add(1)
					wd.latencies = append(wd.latencies, float64(elapsed.Microseconds())/1000.0)
				} else {
					errorReqs.Add(1)
					if isTimeout {
						timeoutReqs.Add(1)
					}
				}
				if code > 0 {
					wd.statuses[code]++
				} else if isTimeout {
					wd.statuses[408]++
				} else {
					wd.statuses[0]++
				}
			}
		}(i)
	}
	wg.Wait()
	actualDuration := time.Since(measureStart).Seconds()

	allLat := make([]float64, 0, successReqs.Load())
	statusCounts := make(map[string]int)
	for _, wd := range workers {
		allLat = append(allLat, wd.latencies...)
		for code, cnt := range wd.statuses {
			key := fmt.Sprintf("%d", code)
			statusCounts[key] += cnt
		}
	}
	sort.Float64s(allLat)

	var sumLat float64
	for _, v := range allLat {
		sumLat += v
	}
	var latStats latencySummary
	if len(allLat) > 0 {
		latStats = latencySummary{
			Min:  round3(allLat[0]),
			Mean: round3(sumLat / float64(len(allLat))),
			P50:  round3(percentile(allLat, 50)),
			P90:  round3(percentile(allLat, 90)),
			P95:  round3(percentile(allLat, 95)),
			P99:  round3(percentile(allLat, 99)),
			Max:  round3(allLat[len(allLat)-1]),
		}
	}

	tot := totalReqs.Load()
	suc := successReqs.Load()
	errCnt := errorReqs.Load()
	errRate := 0.0
	if tot > 0 {
		errRate = round3(float64(errCnt) * 100.0 / float64(tot))
	}

	res := benchResult{
		URL:             *urlStr,
		Mode:            *mode,
		Concurrency:     *concurrency,
		DurationSec:     round3(actualDuration),
		TotalRequests:   tot,
		SuccessRequests: suc,
		ErrorRequests:   errCnt,
		TimeoutRequests: timeoutReqs.Load(),
		ErrorRatePct:    errRate,
		RPS:             round3(float64(tot) / actualDuration),
		SuccessRPS:      round3(float64(suc) / actualDuration),
		BytesRead:       bytesRead.Load(),
		ThroughputMBS:   round3(float64(bytesRead.Load()) / (1024 * 1024) / actualDuration),
		LatencyMS:       latStats,
		StatusCodes:     statusCounts,
	}

	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	_ = enc.Encode(res)
}
