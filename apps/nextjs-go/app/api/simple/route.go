package route

import (
	"encoding/json"
	"net/http"
	"time"
)

type simpleResponse struct {
	Status    string `json:"status"`
	Runtime   string `json:"runtime"`
	Message   string `json:"message"`
	Timestamp int64  `json:"timestamp"`
}

func GET(w http.ResponseWriter, r *http.Request) {
	name := r.URL.Query().Get("name")
	if name == "" {
		name = "benchmark"
	}

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusOK)
	_ = json.NewEncoder(w).Encode(simpleResponse{
		Status:    "ok",
		Runtime:   "go",
		Message:   "Hello, " + name + "!",
		Timestamp: time.Now().UnixMilli(),
	})
}
