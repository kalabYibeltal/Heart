package sidh

// End-to-end cost of every defense on an HONEST SIKEp751 Decapsulate (one request at a time).
// The defense comes from the HB_* environment (p751.ConfigureFromEnv), so one benchmark binary
// covers every arm; system-knob arms (turbo off, pin-min, PERF_CTL pins) are set outside.
// Driven by defense/scripts/cost_eval.sh:
//   HB_STAGES=14 go test -vet=off -run XXX -bench DecapsEnv -benchtime 100x -count 1 ./dh/sidh/
// (-vet=off: the POC's Println calls fail Go 1.21 vet; see CLAUDE.md.)

import (
	"bytes"
	"crypto/rand"
	"testing"

	"github.com/cloudflare/circl/dh/sidh/internal/common"
	"github.com/cloudflare/circl/dh/sidh/internal/p751"
)

func BenchmarkDecapsEnv(b *testing.B) {
	cfg, err := p751.ConfigureFromEnv()
	if err != nil {
		b.Fatal(err)
	}
	defer func() { _ = p751.Configure(p751.DefenseConfig{}) }()
	b.Logf("DEFENSE %+v", cfg)
	kem := NewSike751(rand.Reader)
	sk := NewPrivateKey(common.Fp751, KeyVariantSike)
	pk := NewPublicKey(common.Fp751, KeyVariantSike)
	if err := sk.Generate(rand.Reader); err != nil {
		b.Fatal(err)
	}
	sk.GeneratePublicKey(pk)
	ct := make([]byte, kem.CiphertextSize())
	ssE := make([]byte, kem.SharedSecretSize())
	ssD := make([]byte, kem.SharedSecretSize())
	if err := kem.Encapsulate(ct, ssE, pk); err != nil {
		b.Fatal(err)
	}
	kem.Reset()
	if err := kem.Decapsulate(ssD, sk, pk, ct); err != nil || !bytes.Equal(ssD, ssE) {
		b.Fatal("honest decaps failed under the configured defense")
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		kem.Reset()
		_ = kem.Decapsulate(ssD, sk, pk, ct)
	}
}
