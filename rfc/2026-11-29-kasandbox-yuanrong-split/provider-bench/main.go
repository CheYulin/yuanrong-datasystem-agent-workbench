// Standalone experiment entry; built against the selected runtime shared module.
package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/e2b-dev/infra/packages/shared/pkg/storage"
)

type request struct {
	ID      string `json:"id"`
	Case    string `json:"case"`
	Ordinal int    `json:"ordinal"`
	Offset  int64  `json:"offset"`
	Phase   string `json:"reader_phase"`
	Stage   string `json:"stage,omitempty"`
}

type timings struct {
	Open           int64 `json:"reader_open_ns"`
	Read           int64 `json:"reader_read_ns"`
	Close          int64 `json:"reader_close_ns"`
	SourceRead     int64 `json:"source_read_ns"`
	Decompress     int64 `json:"decompress_ns"`
	Stored         int64 `json:"stored_bytes"`
	Delivered      int64 `json:"delivered_bytes"`
	Readers        int   `json:"range_readers"`
	MeteredReaders int   `json:"metered_readers"`
}

type sample struct {
	Event string `json:"event"`
	request
	Endpoint        string  `json:"endpoint_id"`
	First           bool    `json:"first_request_in_process"`
	NewReader       bool    `json:"new_range_reader"`
	Bytes           int64   `json:"logical_bytes"`
	Alloc           int64   `json:"buffer_alloc_ns"`
	Operation       int64   `json:"operation_ns"`
	OperationStart  int64   `json:"operation_start_unix_ns"`
	OperationEnd    int64   `json:"operation_end_unix_ns"`
	ValidationWait  int64   `json:"validation_barrier_wait_ns"`
	ValidationIO    int64   `json:"validation_io_ns"`
	ValidationCheck int64   `json:"validation_check_ns"`
	Total           int64   `json:"sample_ns"`
	Timing          timings `json:"timing"`
	OK              bool    `json:"ok"`
	Error           string  `json:"error,omitempty"`
}

type worker struct {
	provider               storage.StorageProvider
	blob                   storage.Blob
	seek                   storage.Seekable
	table                  *storage.FrameTable
	data, blobData         []byte
	file, prefix, endpoint string
	cfg                    storage.CompressConfig
	timeout                time.Duration
	first                  atomic.Bool
	emitMu                 sync.Mutex
	pendingMu              sync.Mutex
	pending                map[string]func()
}

func (w *worker) emit(v any) {
	w.emitMu.Lock()
	defer w.emitMu.Unlock()
	if err := json.NewEncoder(os.Stdout).Encode(v); err != nil {
		panic(err)
	}
}

// Inputs are generated outside operation timing; mixed has half zero pages.
func corpus(size int, seed uint64, kind string) []byte {
	b := make([]byte, size)
	state := seed
	for i := 0; i < size; i += 8 {
		state += 0x9e3779b97f4a7c15
		x := state
		x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9
		x = (x ^ (x >> 27)) * 0x94d049bb133111eb
		x ^= x >> 31
		for j := 0; j < 8 && i+j < size; j++ {
			if kind == "random" || (i/4096)%2 != 0 {
				b[i+j] = byte(x >> (8 * j))
			}
		}
	}
	return b
}

// A public compressed RangeReader returns one whole frame at an aligned offset.
// Implement the same logical range recipe for both providers, including copying.
func logicalRead(ctx context.Context, object storage.Seekable, ft *storage.FrameTable, off int64, dst []byte) (t timings, err error) {
	done := 0
	for done < len(dst) {
		start, length := off+int64(done), len(dst)-done
		skip := 0
		target := dst[done:]
		if ft.IsCompressed() {
			frame, e := ft.LocateUncompressed(start)
			if e != nil {
				return t, e
			}
			skip = int(start - frame.Offset)
			start, length = frame.Offset, frame.Length
			target = make([]byte, length)
		}
		began := time.Now()
		reader, _, e := object.OpenRangeReader(ctx, start, int64(length), ft)
		t.Open += time.Since(began).Nanoseconds()
		if e != nil {
			return t, e
		}
		t.Readers++
		began = time.Now()
		_, readErr := io.ReadFull(reader, target)
		t.Read += time.Since(began).Nanoseconds()
		began = time.Now()
		stats, closeErr := reader.Close(ctx)
		t.Close += time.Since(began).Nanoseconds()
		if stats != nil {
			t.MeteredReaders++
			t.SourceRead += stats.Read.Nanoseconds()
			t.Decompress += stats.Decompress.Nanoseconds()
			t.Stored += stats.StoredBytes
			t.Delivered += stats.DeliveredBytes
		}
		if e = errors.Join(readErr, closeErr); e != nil {
			return t, e
		}
		n := min(len(dst)-done, len(target)-skip)
		if n <= 0 {
			return t, errors.New("range made no progress")
		}
		if ft.IsCompressed() {
			copy(dst[done:done+n], target[skip:skip+n])
		}
		done += n
	}
	return t, nil
}

func (w *worker) run(req request) {
	if req.Stage == "validate" {
		w.pendingMu.Lock()
		complete := w.pending[req.ID]
		delete(w.pending, req.ID)
		w.pendingMu.Unlock()
		if complete == nil {
			w.emit(map[string]any{"event": "fatal", "error": "missing pending validation", "id": req.ID})
			return
		}
		complete()
		return
	}
	s := sample{Event: "sample", request: req, Endpoint: w.endpoint, First: !w.first.Swap(true)}
	started := time.Now()
	ctx, cancel := context.WithTimeout(context.Background(), w.timeout)
	defer cancel()
	var err error
	var got, want []byte
	var writeBlob storage.Blob
	var writeSeek storage.Seekable
	var writtenTable *storage.FullFrameTable
	alloc := time.Now()
	switch req.Case {
	case "blob_put":
		s.Bytes = int64(len(w.blobData))
	case "blob_write_to":
		s.Bytes = int64(len(w.blobData))
		got = make([]byte, 0, len(w.blobData))
	case "range_4k":
		s.Bytes = 4 << 10
		got = make([]byte, s.Bytes)
		s.NewReader = true
	case "range_4m":
		s.Bytes = 4 << 20
		got = make([]byte, s.Bytes)
		s.NewReader = true
	case "seekable_store_file":
		s.Bytes = int64(len(w.data))
	default:
		err = errors.New("unknown benchmark case")
	}
	s.Alloc = time.Since(alloc).Nanoseconds()
	began := time.Now()
	s.OperationStart = began.UnixNano()
	if err == nil {
		switch req.Case {
		case "blob_put":
			writeBlob, err = w.provider.OpenBlob(ctx, w.prefix+"writes/"+req.ID)
			if err == nil {
				err = writeBlob.Put(ctx, w.blobData)
			}
		case "blob_write_to":
			b := bytes.NewBuffer(got)
			var n int64
			n, err = w.blob.WriteTo(ctx, b)
			got = b.Bytes()
			if err == nil && n != s.Bytes {
				err = errors.New("WriteTo returned wrong byte count")
			}
			want = w.blobData
		case "range_4k", "range_4m":
			if req.Offset < 0 || req.Offset+s.Bytes > int64(len(w.data)) {
				err = errors.New("range outside deterministic input")
				break
			}
			s.Timing, err = logicalRead(ctx, w.seek, w.table, req.Offset, got)
			want = w.data[req.Offset : req.Offset+s.Bytes]
		case "seekable_store_file":
			writeSeek, err = w.provider.OpenSeekable(ctx, w.prefix+"writes/"+req.ID+"/memfile")
			if err == nil {
				writtenTable, _, err = writeSeek.StoreFile(ctx, w.file, storage.WithCompressConfig(w.cfg))
			}
		}
	}
	s.OperationEnd = time.Now().UnixNano()
	s.Operation = time.Since(began).Nanoseconds()
	operationDone := time.Now()
	// Validation starts only after all operations in this wave have finished.
	complete := func() {
		ctx, cancel := context.WithTimeout(context.Background(), w.timeout)
		defer cancel()
		s.ValidationWait = time.Since(operationDone).Nanoseconds()
		// Write read-back is validation I/O, never folded into the write latency.
		began = time.Now()
		if err == nil && writeBlob != nil {
			var b bytes.Buffer
			_, err = writeBlob.WriteTo(ctx, &b)
			got, want = b.Bytes(), w.blobData
		}
		if err == nil && writeSeek != nil {
			got, want = make([]byte, len(w.data)), w.data
			_, err = logicalRead(ctx, writeSeek, writtenTable.Table(), 0, got)
		}
		s.ValidationIO = time.Since(began).Nanoseconds()
		began = time.Now()
		if err == nil && !bytes.Equal(got, want) {
			err = errors.New("deterministic byte comparison failed")
		}
		s.ValidationCheck = time.Since(began).Nanoseconds()
		s.OK = err == nil
		if err != nil {
			s.Error = err.Error()
		}
		s.Total = time.Since(started).Nanoseconds()
		w.emit(s)
	}
	w.pendingMu.Lock()
	w.pending[req.ID] = complete
	w.pendingMu.Unlock()
	interim := s
	interim.Event = "operation_done"
	interim.OK = err == nil
	if err != nil {
		interim.Error = err.Error()
	}
	w.emit(interim)
}

func main() {
	if err := execute(); err != nil {
		_ = json.NewEncoder(os.Stdout).Encode(map[string]any{"event": "fatal", "error": err.Error()})
		os.Exit(1)
	}
}

func execute() error {
	url := flag.String("url", "", "public storage URL; endpoints are supplied through environment")
	action := flag.String("action", "worker", "prepare, worker, or cleanup")
	endpoint := flag.String("endpoint-id", "", "nonsecret instance label")
	prefix := flag.String("prefix", "", "unique controller-owned object prefix")
	tablePath := flag.String("frame-table", "", "external frame-table file")
	dataMiB := flag.Int("data-mib", 64, "seekable logical size")
	blobKiB := flag.Int("blob-kib", 4096, "blob size")
	seed := flag.Uint64("seed", 258, "input seed")
	kind := flag.String("corpus", "mixed", "mixed or random")
	compression := flag.String("compression", "none", "none, zstd, or lz4")
	level := flag.Int("level", 2, "zstd EncoderLevel 1-4; runtime LZ4 uses Fast")
	frameKiB := flag.Int("frame-kib", 2048, "common compression frame size")
	encodeWorkers := flag.Int("encode-workers", 1, "common frame workers")
	timeout := flag.Duration("timeout", 2*time.Minute, "per request and setup operation timeout")
	flag.Parse()
	if *endpoint == "" || !strings.HasPrefix(*prefix, "provider-bench/") || strings.Contains(*prefix, "..") || !strings.HasSuffix(*prefix, "/") {
		return errors.New("endpoint ID and controller-owned provider-bench/ prefix required")
	}
	if *dataMiB < 4 || *dataMiB > 1024 || *blobKiB < 1 || *blobKiB > *dataMiB*1024 || *blobKiB > 4096 {
		return errors.New("invalid sizes (blob must be <=4 MiB)")
	}
	if *kind != "mixed" && *kind != "random" {
		return errors.New("unknown corpus")
	}
	if *compression != "none" && *compression != "zstd" && *compression != "lz4" {
		return errors.New("unknown compression")
	}
	if *compression == "zstd" && (*level < 1 || *level > 4) {
		return errors.New("zstd EncoderLevel must be 1-4")
	}
	if *frameKiB <= 0 || *encodeWorkers <= 0 || *timeout <= 0 {
		return errors.New("positive frame size, workers and timeout required")
	}
	spec, err := storage.ParseStorageURL(*url)
	if err != nil {
		return err
	}
	if spec.Provider != storage.MooncakeStorageProvider && spec.Provider != storage.YuanRongStorageProvider {
		return errors.New("benchmark accepts only public Mooncake and YuanRong factories")
	}
	if spec.Provider == storage.YuanRongStorageProvider && os.Getenv("YR_PART_CHECKSUM") != "none" {
		return errors.New("fair run requires explicit YR_PART_CHECKSUM=none")
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	setup := map[string]any{"event": "ready", "endpoint_id": *endpoint, "action": *action, "pid": os.Getpid()}
	began := time.Now()
	// This is a provider lifetime context, not a short factory-call timeout.
	// The external controller bounds startup and reaps failed client processes.
	provider, err := storage.NewProvider(ctx, spec)
	if err != nil {
		return err
	}
	if closer, ok := provider.(interface{ Close() error }); ok {
		defer closer.Close()
	}
	setup["factory_ns"] = time.Since(began).Nanoseconds()
	if *action == "cleanup" {
		cleanCtx, stop := context.WithTimeout(ctx, *timeout)
		defer stop()
		err := provider.DeleteObjectsWithPrefix(cleanCtx, *prefix)
		setup["ok"] = err == nil
		if err != nil {
			setup["error"] = err.Error()
		}
		return json.NewEncoder(os.Stdout).Encode(setup)
	}
	w := &worker{pending: make(map[string]func()), provider: provider, prefix: *prefix, endpoint: *endpoint, timeout: *timeout, cfg: storage.CompressConfig{Enabled: *compression != "none", Type: *compression, Level: *level, FrameSizeKB: *frameKiB, FrameEncodeWorkers: *encodeWorkers, EncoderConcurrency: 1, MinPartSizeMB: 8}}
	began = time.Now()
	w.data = corpus(*dataMiB<<20, *seed, *kind)
	w.blobData = w.data[:*blobKiB<<10]
	setup["input_generate_ns"] = time.Since(began).Nanoseconds()
	began = time.Now()
	digest := sha256.Sum256(w.data)
	setup["payload_sha256"] = hex.EncodeToString(digest[:])
	setup["input_hash_ns"] = time.Since(began).Nanoseconds()
	began = time.Now()
	dir, err := os.MkdirTemp("", "provider-bench-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	w.file = filepath.Join(dir, "payload")
	if err = os.WriteFile(w.file, w.data, 0600); err != nil {
		return err
	}
	setup["input_file_ns"] = time.Since(began).Nanoseconds()
	began = time.Now()
	w.blob, err = provider.OpenBlob(ctx, *prefix+"read-blob")
	if err != nil {
		return err
	}
	w.seek, err = provider.OpenSeekable(ctx, *prefix+"read-seekable/memfile")
	if err != nil {
		return err
	}
	setup["handles_ns"] = time.Since(began).Nanoseconds()
	if *action == "prepare" {
		prepCtx, stop := context.WithTimeout(ctx, *timeout)
		defer stop()
		began = time.Now()
		if err = w.blob.Put(prepCtx, w.blobData); err != nil {
			return err
		}
		setup["blob_put_ns"] = time.Since(began).Nanoseconds()
		began = time.Now()
		full, _, e := w.seek.StoreFile(prepCtx, w.file, storage.WithCompressConfig(w.cfg))
		if e != nil {
			return e
		}
		setup["store_file_ns"] = time.Since(began).Nanoseconds()
		w.table = full.Table()
		var table bytes.Buffer
		if err = w.table.Serialize(&table); err != nil {
			return err
		}
		if err = os.WriteFile(*tablePath, table.Bytes(), 0600); err != nil {
			return err
		}
		began = time.Now()
		var b bytes.Buffer
		if _, err = w.blob.WriteTo(prepCtx, &b); err != nil {
			return err
		}
		got := make([]byte, len(w.data))
		if _, err = logicalRead(prepCtx, w.seek, w.table, 0, got); err != nil {
			return err
		}
		size, e := w.seek.Size(prepCtx)
		if e != nil {
			return e
		}
		if size != int64(len(w.data)) || !bytes.Equal(got, w.data) || !bytes.Equal(b.Bytes(), w.blobData) {
			return errors.New("prepare read-back mismatch")
		}
		setup["prepare_validation_ns"] = time.Since(began).Nanoseconds()
		setup["ok"] = true
		w.emit(setup)
		return nil
	}
	if *action != "worker" {
		return errors.New("unknown action")
	}
	table, err := os.ReadFile(*tablePath)
	if err != nil {
		return err
	}
	w.table, err = storage.DeserializeFrameTable(bytes.NewReader(table))
	if err != nil {
		return err
	}
	w.emit(setup)
	scanner := bufio.NewScanner(os.Stdin)
	var jobs sync.WaitGroup
	for scanner.Scan() {
		var req request
		if err = json.Unmarshal(scanner.Bytes(), &req); err != nil {
			break
		}
		if strings.ContainsAny(req.ID, "/\\") || req.ID == "" {
			err = errors.New("invalid request ID")
			break
		}
		jobs.Add(1)
		go func(r request) { defer jobs.Done(); w.run(r) }(req)
	}
	jobs.Wait()
	return errors.Join(err, scanner.Err())
}
