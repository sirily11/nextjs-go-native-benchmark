package route

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"sort"
	"strings"
)

type orderItem struct {
	ID       string   `json:"id"`
	Category string   `json:"category"`
	Price    float64  `json:"price"`
	Quantity float64  `json:"quantity"`
	Rating   float64  `json:"rating"`
	Tags     []string `json:"tags,omitempty"`
}

type mediumRequest struct {
	Seed  int         `json:"seed"`
	Items []orderItem `json:"items"`
}

type categoryStats struct {
	Count        int     `json:"count"`
	TotalRevenue float64 `json:"totalRevenue"`
	AvgRating    float64 `json:"avgRating"`
	MinPrice     float64 `json:"minPrice"`
	MaxPrice     float64 `json:"maxPrice"`
}

type topItem struct {
	ID       string  `json:"id"`
	Category string  `json:"category"`
	Revenue  float64 `json:"revenue"`
}

type mediumResponse struct {
	Runtime    string                   `json:"runtime"`
	ItemCount  int                      `json:"itemCount"`
	Categories map[string]categoryStats `json:"categories"`
	TopItems   []topItem                `json:"topItems"`
	P50Revenue float64                  `json:"p50Revenue"`
	P95Revenue float64                  `json:"p95Revenue"`
	Checksum   string                   `json:"checksum"`
}

type catAccum struct {
	count        int
	totalRevenue float64
	sumRating    float64
	minPrice     float64
	maxPrice     float64
}

type scoredItem struct {
	item    orderItem
	revenue float64
}

func round2(v float64) float64 {
	return math.Round(v*100) / 100
}

func round3(v float64) float64 {
	return math.Round(v*1000) / 1000
}

func POST(w http.ResponseWriter, r *http.Request) {
	var body mediumRequest
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"error":"invalid json"}`))
		return
	}
	if len(body.Items) == 0 {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"error":"items required"}`))
		return
	}

	validItems := make([]scoredItem, 0, len(body.Items))
	accMap := make(map[string]*catAccum, 16)

	for _, it := range body.Items {
		if it.Price <= 0 || it.Quantity <= 0 {
			continue
		}
		rev := it.Price * it.Quantity
		validItems = append(validItems, scoredItem{item: it, revenue: rev})

		acc, ok := accMap[it.Category]
		if !ok {
			accMap[it.Category] = &catAccum{
				count:        1,
				totalRevenue: rev,
				sumRating:    it.Rating,
				minPrice:     it.Price,
				maxPrice:     it.Price,
			}
		} else {
			acc.count++
			acc.totalRevenue += rev
			acc.sumRating += it.Rating
			if it.Price < acc.minPrice {
				acc.minPrice = it.Price
			}
			if it.Price > acc.maxPrice {
				acc.maxPrice = it.Price
			}
		}
	}

	sort.Slice(validItems, func(i, j int) bool {
		if validItems[i].revenue != validItems[j].revenue {
			return validItems[i].revenue > validItems[j].revenue
		}
		return validItems[i].item.ID < validItems[j].item.ID
	})

	topN := 10
	if len(validItems) < topN {
		topN = len(validItems)
	}
	topItems := make([]topItem, topN)
	for i := 0; i < topN; i++ {
		topItems[i] = topItem{
			ID:       validItems[i].item.ID,
			Category: validItems[i].item.Category,
			Revenue:  round2(validItems[i].revenue),
		}
	}

	n := len(validItems)
	var p50Rev, p95Rev float64
	if n > 0 {
		// validItems is descending, so ascending index k maps to n-1-k
		idx50 := int(math.Floor(float64(n-1) * 0.5))
		idx95 := int(math.Floor(float64(n-1) * 0.95))
		p50Rev = round2(validItems[n-1-idx50].revenue)
		p95Rev = round2(validItems[n-1-idx95].revenue)
	}

	catKeys := make([]string, 0, len(accMap))
	for k := range accMap {
		catKeys = append(catKeys, k)
	}
	sort.Strings(catKeys)

	categories := make(map[string]categoryStats, len(catKeys))
	var sb strings.Builder
	sb.WriteString(fmt.Sprintf("seed=%d;count=%d;", body.Seed, n))
	for _, cat := range catKeys {
		acc := accMap[cat]
		st := categoryStats{
			Count:        acc.count,
			TotalRevenue: round2(acc.totalRevenue),
			AvgRating:    round3(acc.sumRating / float64(acc.count)),
			MinPrice:     acc.minPrice,
			MaxPrice:     acc.maxPrice,
		}
		categories[cat] = st
		sb.WriteString(fmt.Sprintf("%s:%d:%.2f;", cat, st.Count, st.TotalRevenue))
	}

	// Iterative SHA-256 signing chain (50 rounds)
	digest := []byte(sb.String())
	for i := 0; i < 50; i++ {
		sum := sha256.Sum256(digest)
		digest = sum[:]
	}

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	_ = json.NewEncoder(w).Encode(mediumResponse{
		Runtime:    "go",
		ItemCount:  n,
		Categories: categories,
		TopItems:   topItems,
		P50Revenue: p50Rev,
		P95Revenue: p95Rev,
		Checksum:   hex.EncodeToString(digest),
	})
}
