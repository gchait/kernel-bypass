// Transfer N bytes over loopback in one process, client and server, and report
// throughput and CPU seconds per GB.
//
// usage: quicbench quic|tls|tcp BYTES
//
//	quic  quic-go (userspace QUIC over the kernel's UDP sockets); set
//	      QUIC_GO_DISABLE_GSO=true to turn off UDP GSO
//	tls   Go crypto/tls over a kernel TCP socket
//	tcp   a kernel TCP socket with no encryption
//
// quic and tls both negotiate TLS 1.3 with AES-128-GCM, so the encryption work is the
// same.
package main

import (
	"context"
	"crypto/rand"
	"crypto/rsa"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"fmt"
	"io"
	"math/big"
	"net"
	"os"
	"strconv"
	"syscall"
	"time"

	"github.com/quic-go/quic-go"
)

func tlsConfig() *tls.Config {
	key, _ := rsa.GenerateKey(rand.Reader, 2048)
	tmpl := x509.Certificate{
		SerialNumber: big.NewInt(1),
		Subject:      pkix.Name{CommonName: "bench"},
		NotBefore:    time.Now(),
		NotAfter:     time.Now().Add(time.Hour),
		DNSNames:     []string{"localhost"},
	}
	der, _ := x509.CreateCertificate(rand.Reader, &tmpl, &tmpl, &key.PublicKey, key)
	return &tls.Config{
		Certificates: []tls.Certificate{
			{Certificate: [][]byte{der}, PrivateKey: key},
		},
		InsecureSkipVerify: true,
		NextProtos:         []string{"bench"},
		MinVersion:         tls.VersionTLS13,
		CipherSuites:       []uint16{tls.TLS_AES_128_GCM_SHA256},
	}
}

func cpu() float64 {
	var ru syscall.Rusage
	syscall.Getrusage(syscall.RUSAGE_SELF, &ru)
	return float64(ru.Utime.Nano()+ru.Stime.Nano()) / 1e9
}

func send(w io.Writer, n int64) {
	buf := make([]byte, 64<<10)
	for n > 0 {
		k := int64(len(buf))
		if n < k {
			k = n
		}
		if _, err := w.Write(buf[:k]); err != nil {
			panic(err)
		}
		n -= k
	}
}

func main() {
	mode := os.Args[1]
	n, _ := strconv.ParseInt(os.Args[2], 10, 64)
	cfg := tlsConfig()
	done := make(chan int64)
	var start time.Time
	var cpu0 float64
	ctx := context.Background()

	switch mode {
	case "quic":
		qcfg := &quic.Config{
			MaxStreamReceiveWindow:     32 << 20,
			MaxConnectionReceiveWindow: 64 << 20,
		}
		ln, err := quic.ListenAddr("127.0.0.1:4433", cfg, qcfg)
		if err != nil {
			panic(err)
		}
		go func() {
			conn, _ := ln.Accept(ctx)
			str, _ := conn.AcceptStream(ctx)
			got, _ := io.Copy(io.Discard, str)
			done <- got
		}()
		conn, err := quic.DialAddr(ctx, "127.0.0.1:4433", cfg, qcfg)
		if err != nil {
			panic(err)
		}
		str, _ := conn.OpenStreamSync(ctx)
		start, cpu0 = time.Now(), cpu()
		send(str, n)
		str.Close()
	case "tls", "tcp":
		ln, _ := net.Listen("tcp", "127.0.0.1:4433")
		go func() {
			c, _ := ln.Accept()
			if mode == "tls" {
				c = tls.Server(c, cfg)
			}
			got, _ := io.Copy(io.Discard, c)
			done <- got
		}()
		c, _ := net.Dial("tcp", "127.0.0.1:4433")
		if mode == "tls" {
			tc := tls.Client(c, cfg)
			tc.Handshake()
			c = tc
		}
		start, cpu0 = time.Now(), cpu()
		send(c, n)
		c.(interface{ CloseWrite() error }).CloseWrite()
	}
	got := <-done
	secs, cpus := time.Since(start).Seconds(), cpu()-cpu0
	gb := float64(got) / 1e9
	fmt.Printf("mode=%s bytes=%d gbps=%.2f cpu_s_per_gb=%.2f\n",
		mode, got, gb*8/secs, cpus/gb)
}
