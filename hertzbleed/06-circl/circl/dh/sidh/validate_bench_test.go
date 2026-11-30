package sidh

// End-to-end cost of CIRCL's Hertzbleed fix (CLN validation, HB_VALIDATE) on SIKEp751
// Decapsulate with an HONEST ciphertext (accept path: validation + full decaps).
// The "attack" sub-benchmarks time the reject path on the Hertzbleed ct for reference.
//   go test -vet=off -run XXX -bench DecapsValidation -benchtime 100x -count 5 ./dh/sidh/
// (-vet=off: the POC's Println calls fail Go 1.21 vet; see CLAUDE.md.)

import (
	"bytes"
	"crypto/rand"
	"testing"

	"github.com/cloudflare/circl/dh/sidh/internal/common"
	"github.com/cloudflare/circl/dh/sidh/internal/p751"
)

func BenchmarkDecapsValidation(b *testing.B) {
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

	for _, v := range []struct {
		name string
		cfg  p751.DefenseConfig
	}{{"honest/none", p751.DefenseConfig{}}, {"honest/validate", p751.DefenseConfig{Validate: true}}} {
		b.Run(v.name, func(b *testing.B) {
			if err := p751.Configure(v.cfg); err != nil {
				b.Fatal(err)
			}
			defer func() { _ = p751.Configure(p751.DefenseConfig{}) }()
			kem.Reset()
			if err := kem.Decapsulate(ssD, sk, pk, ct); err != nil || !bytes.Equal(ssD, ssE) {
				b.Fatalf("honest decaps failed under %s", v.name)
			}
			b.ResetTimer()
			for i := 0; i < b.N; i++ {
				kem.Reset()
				_ = kem.Decapsulate(ssD, sk, pk, ct)
			}
		})
	}
}
