//go:build linux && yuanrong

// Probe one real SDK write gate and one read callback against a disposable worker.
package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"
	"unsafe"

	"gitcode.com/openeuler/KASandbox/storage-yr/native"
)

const partBytes = 4 << 20

type region struct {
	Device string `json:"device"`
	Inode  uint64 `json:"inode"`
	Offset uint64 `json:"offset"`
	Length uint64 `json:"length"`
}

type memoryMap struct {
	region
	address uint64
}

func sharedMaps(pid string) ([]memoryMap, error) {
	data, err := os.ReadFile("/proc/" + pid + "/maps")
	if err != nil {
		return nil, err
	}
	var result []memoryMap
	for _, line := range strings.Split(string(data), "\n") {
		fields := strings.Fields(line)
		if len(fields) < 6 || len(fields[1]) != 4 || fields[1][3] != 's' || !strings.HasPrefix(fields[5], "/memfd:") {
			continue
		}
		lo, hi, ok := strings.Cut(fields[0], "-")
		first, e1 := strconv.ParseUint(lo, 16, 64)
		last, e2 := strconv.ParseUint(hi, 16, 64)
		offset, e3 := strconv.ParseUint(fields[2], 16, 64)
		inode, e4 := strconv.ParseUint(fields[4], 10, 64)
		if !ok || errors.Join(e1, e2, e3, e4) != nil || inode == 0 || last <= first {
			return nil, fmt.Errorf("malformed shared memfd mapping in %s", pid)
		}
		result = append(result, memoryMap{region{fields[3], inode, offset, last - first}, first})
	}
	return result, nil
}

func backing(data []byte, workers []memoryMap) (region, error) {
	if len(data) != partBytes {
		return region{}, fmt.Errorf("callback got %d bytes", len(data))
	}
	address := uint64(uintptr(unsafe.Pointer(unsafe.SliceData(data))))
	maps, err := sharedMaps("self")
	if err != nil {
		return region{}, err
	}
	for _, m := range maps {
		if address < m.address || address+partBytes > m.address+m.Length {
			continue
		}
		offset := m.Offset + address - m.address
		for _, worker := range workers {
			if m.Device == worker.Device && m.Inode == worker.Inode && offset >= worker.Offset &&
				offset+partBytes <= worker.Offset+worker.Length {
				return region{m.Device, m.Inode, offset, partBytes}, nil
			}
		}
	}
	return region{}, errors.New("callback bytes do not have a shared memfd range with the worker")
}

type writeResult struct {
	handled bool
	err     error
}

func absent(ctx context.Context, client *native.Client, key string) error {
	err := client.WithReadBuffer(ctx, key, func([]byte) error { return errors.New("unpublished buffer was readable") })
	if !errors.Is(err, native.ErrNotFound) {
		return errors.Join(errors.New("expected the key to be absent"), err)
	}
	return nil
}

func verifyWrite(ctx context.Context, writer, reader *native.Client, key string, src *os.File, digest [32]byte,
	workers []memoryMap, publish bool,
) (region, error) {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	gate := make(chan struct{})
	filled := make(chan region, 1)
	finished := make(chan writeResult, 1)
	go func() {
		handled, err := writer.PutWithBufferAfterCommit(ctx, key, partBytes, func(data []byte) error {
			r, err := backing(data, workers)
			if err != nil {
				return err
			}
			if _, err = src.ReadAt(data, 0); err != nil {
				return err
			}
			filled <- r
			return nil
		}, gate)
		finished <- writeResult{handled, err}
	}()
	var writable region
	select {
	case writable = <-filled:
	case result := <-finished:
		return region{}, errors.Join(errors.New("writer completed without providing shared bytes"), result.err)
	case <-ctx.Done():
		result := <-finished
		return region{}, errors.Join(ctx.Err(), result.err)
	}
	if err := absent(ctx, reader, key); err != nil {
		cancel()
		<-finished
		return region{}, err
	}
	if !publish {
		cancel()
		result := <-finished
		if !result.handled || !errors.Is(result.err, context.Canceled) {
			return region{}, errors.Join(errors.New("cancel did not discard the unpublished write"), result.err)
		}
		return writable, absent(context.WithoutCancel(ctx), reader, key)
	}
	close(gate)
	result := <-finished
	if !result.handled || result.err != nil {
		return region{}, errors.Join(errors.New("write did not publish the shared buffer"), result.err)
	}
	return writable, reader.WithReadBuffer(ctx, key, func(data []byte) error {
		readable, err := backing(data, workers)
		if err != nil {
			return err
		}
		if readable != writable || sha256.Sum256(data) != digest {
			return errors.New("read callback did not return the published memfd range and bytes")
		}
		return nil
	})
}

func run(port int, workerPID string) error {
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	local := true
	config := native.Config{Host: "127.0.0.1", Port: port, EnableLocalCache: &local, RequestTimeoutMs: 4000}
	writer, err := native.Connect(ctx, config)
	if err != nil {
		return err
	}
	defer writer.Close()
	reader, err := native.Connect(ctx, config)
	if err != nil {
		return err
	}
	defer reader.Close()
	var nonce [16]byte
	if _, err = rand.Read(nonce[:]); err != nil {
		return err
	}
	key := "kas-shm-probe-" + hex.EncodeToString(nonce[:])
	defer writer.Delete(context.WithoutCancel(ctx), []string{key})

	src, err := os.CreateTemp("", "kas-shm-probe-source-")
	if err != nil {
		return err
	}
	defer os.Remove(src.Name())
	defer src.Close()
	payload := make([]byte, partBytes)
	for i := range payload {
		payload[i] = byte(i*17 + i/4096)
	}
	if _, err = src.Write(payload); err != nil {
		return err
	}
	digest := sha256.Sum256(payload)
	workers, err := sharedMaps(workerPID)
	if err != nil {
		return err
	}
	canceled, err := verifyWrite(ctx, writer, reader, key, src, digest, workers, false)
	if err != nil {
		return err
	}
	published, err := verifyWrite(ctx, writer, reader, key, src, digest, workers, true)
	if err != nil {
		return err
	}
	return json.NewEncoder(os.Stdout).Encode(map[string]any{
		"status": "PASS", "canceled_write_range": canceled, "matching_write_read_range": published,
		"sha256": hex.EncodeToString(digest[:]), "bytes": partBytes,
	})
}

func main() {
	port := flag.Int("port", 0, "disposable worker port")
	worker := flag.Int("worker-pid", 0, "disposable worker process")
	flag.Parse()
	if *port < 1 || *worker < 2 {
		fmt.Fprintln(os.Stderr, "port and worker PID are required")
		os.Exit(2)
	}
	if err := run(*port, strconv.Itoa(*worker)); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
