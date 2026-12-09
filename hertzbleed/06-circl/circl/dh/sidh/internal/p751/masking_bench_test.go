// Hertzbleed defense project — Class 1 MASKING microbenchmark (estimate only; the ladder is NOT masked).
//
// 2-share additive (arithmetic) masking over F_p²: x = x0 + x1, with x1 uniform. Products use the
// ISW / Trichina form with ONE fresh uniform mask r per multiplication:
//
//	z0 = x0·y0 − r
//	z1 = x1·y1 + ((r + x0·y1) + x1·y0)        ⇒ z0 + z1 = x·y
//
// Squaring: same with y = x (cross term x0·x1 added twice). Linear ops act share-wise (2×).
// Randomness: AES-CTR keystream (AES-NI), rejection-sampled to [0, p) — what a real masked
// implementation would use; crypto/rand per call would dominate the cost.
//
//	go test -run 'Masked' ./dh/sidh/internal/p751/                       # correctness
//	go test -run XXX -bench 'Masking|DecapsParts' ./dh/sidh/internal/p751/ # costs
//	go test -tags hbcount -run OpCounts -v ./dh/sidh/internal/p751/        # op counts
//
// analysis/masking_estimate.py combines the three into the masked ladder+isogeny estimate.
package p751

import (
	"crypto/aes"
	"crypto/cipher"
	crand "crypto/rand"
	"encoding/binary"
	"fmt"
	"testing"

	. "github.com/cloudflare/circl/dh/sidh/internal/common"
)

// ---- fast CSPRNG for masks -------------------------------------------------

type maskRNG struct {
	ctr cipher.Stream
	buf [8192]byte
	pos int
}

func newMaskRNG() *maskRNG {
	var key [16]byte
	var iv [aes.BlockSize]byte
	if _, err := crand.Read(key[:]); err != nil {
		panic(err)
	}
	b, err := aes.NewCipher(key[:])
	if err != nil {
		panic(err)
	}
	g := &maskRNG{ctr: cipher.NewCTR(b, iv[:])}
	g.pos = len(g.buf)
	return g
}

func (g *maskRNG) word() uint64 {
	if g.pos+8 > len(g.buf) {
		for i := range g.buf {
			g.buf[i] = 0
		}
		g.ctr.XORKeyStream(g.buf[:], g.buf[:])
		g.pos = 0
	}
	v := binary.LittleEndian.Uint64(g.buf[g.pos:])
	g.pos += 8
	return v
}

// fp returns a uniform element of [0, p) (rejection sampling on public randomness). Any value in
// [0, p) is a valid Montgomery-domain representative, and uniform stays uniform under ·R⁻¹.
func (g *maskRNG) fp(x *Fp) {
	top := uint64(1)<<uint(64-leadingZeros(P751[FpWords-1])) - 1
	for {
		for i := 0; i < FpWords; i++ {
			x[i] = g.word()
		}
		x[FpWords-1] &= top
		if lessThanP(x) {
			return
		}
	}
}

func (g *maskRNG) fp2(x *Fp2) { g.fp(&x.A); g.fp(&x.B) }

func leadingZeros(w uint64) int {
	n := 0
	for i := 63; i >= 0 && w>>uint(i)&1 == 0; i-- {
		n++
	}
	return n
}

func lessThanP(x *Fp) bool { // variable time: only ever applied to fresh public-independent randomness
	for i := FpWords - 1; i >= 0; i-- {
		if x[i] != P751[i] {
			return x[i] < P751[i]
		}
	}
	return false
}

// ---- masked F_p² arithmetic ------------------------------------------------

type maskedFp2 [2]Fp2

func maskFp2(g *maskRNG, out *maskedFp2, x *Fp2) {
	g.fp2(&out[1])
	sub(&out[0], x, &out[1])
}

func unmaskFp2(out *Fp2, m *maskedFp2) { add(out, &m[0], &m[1]) }

func maskedAdd(z, x, y *maskedFp2) {
	add(&z[0], &x[0], &y[0])
	add(&z[1], &x[1], &y[1])
}

func maskedMul(g *maskRNG, z, x, y *maskedFp2) {
	var r, t00, t11, t01, t10 Fp2
	g.fp2(&r)
	mul(&t00, &x[0], &y[0])
	mul(&t11, &x[1], &y[1])
	mul(&t01, &x[0], &y[1])
	mul(&t10, &x[1], &y[0])
	sub(&z[0], &t00, &r)
	add(&t01, &r, &t01)
	add(&t01, &t01, &t10)
	add(&z[1], &t11, &t01)
}

func maskedSqr(g *maskRNG, z, x *maskedFp2) {
	var r, t00, t11, t01 Fp2
	g.fp2(&r)
	sqr(&t00, &x[0])
	sqr(&t11, &x[1])
	mul(&t01, &x[0], &x[1])
	sub(&z[0], &t00, &r)
	add(&t00, &r, &t01)
	add(&t00, &t00, &t01)
	add(&z[1], &t11, &t00)
}

func normFp2(x *Fp2) Fp2 { var y Fp2; FromMontgomery(&y, x); return y }

// ---- correctness ---------------------------------------------------------

func TestMaskedFp2MulSqr(t *testing.T) {
	g := newMaskRNG()
	for i := 0; i < 200; i++ {
		x, y := randomFp2(), randomFp2()
		var mx, my, mz maskedFp2
		maskFp2(g, &mx, &x)
		maskFp2(g, &my, &y)
		var back Fp2
		unmaskFp2(&back, &mx)
		if normFp2(&back) != normFp2(&x) {
			t.Fatal("mask/unmask round trip failed")
		}
		var want, got Fp2
		maskedMul(g, &mz, &mx, &my)
		unmaskFp2(&got, &mz)
		mul(&want, &x, &y)
		if normFp2(&got) != normFp2(&want) {
			t.Fatal("masked mul != mul")
		}
		maskedSqr(g, &mz, &mx)
		unmaskFp2(&got, &mz)
		sqr(&want, &x)
		if normFp2(&got) != normFp2(&want) {
			t.Fatal("masked sqr != sqr")
		}
		// chained (shares stay valid as inputs): (x·y)² via masked ops
		maskedMul(g, &mz, &mx, &my)
		maskedSqr(g, &mz, &mz)
		unmaskFp2(&got, &mz)
		mul(&want, &x, &y)
		sqr(&want, &want)
		if normFp2(&got) != normFp2(&want) {
			t.Fatal("chained masked ops wrong")
		}
	}
}

// ---- operation counts (needs -tags hbcount) ----------------------------------

func TestOpCountsDecaps(t *testing.T) {
	if !countOps {
		t.Skip("build with -tags hbcount")
	}
	_ = Configure(DefenseConfig{})
	skA := randScalar(t, params.A.SecretBitLen)[:params.A.SecretByteLen]
	skB := randScalar(t, params.B.SecretBitLen)[:params.B.SecretByteLen]
	var pkA [3]Fp2
	PublicKeyGenA(&pkA, skA)
	ss := make([]byte, params.SharedSecretSize)

	curve, P, Q, PmQ := bobInputs()
	ResetOpCounts()
	ScalarMul3Pt(&curve, &P, &Q, &PmQ, params.B.SecretBitLen, skB)
	lm, ls, li := OpCounts()
	ResetOpCounts()
	DeriveSecretB(ss, skB, &pkA)
	dm, ds, di := OpCounts()
	fmt.Printf("OPCOUNT ladder mul=%d sqr=%d inv=%d\n", lm, ls, li)
	fmt.Printf("OPCOUNT derive_b mul=%d sqr=%d inv=%d\n", dm, ds, di)
}

// ---- benchmarks ----------------------------------------------------------

var sinkFp2 Fp2
var sinkM maskedFp2

func BenchmarkMasking(b *testing.B) {
	g := newMaskRNG()
	x, y := randomFp2(), randomFp2()
	var mx, my, mz maskedFp2
	maskFp2(g, &mx, &x)
	maskFp2(g, &my, &y)
	var z Fp2
	b.Run("mul", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			mul(&z, &x, &y)
		}
	})
	b.Run("sqr", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			sqr(&z, &x)
		}
	})
	b.Run("inv", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			inv(&z, &x)
		}
	})
	b.Run("add", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			add(&z, &x, &y)
		}
	})
	b.Run("rand_fp2", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			g.fp2(&z)
		}
	})
	b.Run("masked_mul", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			maskedMul(g, &mz, &mx, &my)
		}
	})
	b.Run("masked_sqr", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			maskedSqr(g, &mz, &mx)
		}
	})
	b.Run("masked_add", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			maskedAdd(&mz, &mx, &my)
		}
	})
	sinkFp2, sinkM = z, mz
}

// Unmasked time of the two parts the estimate scales: the Bob ladder and all of DeriveSecretB
// (ladder + 3-isogeny tree + j-invariant).
func BenchmarkDecapsParts(b *testing.B) {
	_ = Configure(DefenseConfig{})
	skA := make([]byte, params.A.SecretByteLen)
	skB := make([]byte, params.B.SecretByteLen)
	_, _ = crand.Read(skA)
	_, _ = crand.Read(skB)
	skB[len(skB)-1] &= 0x01 // < 2^377 like the real key space (value only matters for timing shape)
	var pkA [3]Fp2
	PublicKeyGenA(&pkA, skA)
	ss := make([]byte, params.SharedSecretSize)
	curve, P, Q, PmQ := bobInputs()
	b.Run("ladder", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			ScalarMul3Pt(&curve, &P, &Q, &PmQ, params.B.SecretBitLen, skB)
		}
	})
	b.Run("derive_b", func(b *testing.B) {
		for n := 0; n < b.N; n++ {
			DeriveSecretB(ss, skB, &pkA)
		}
	})
}
