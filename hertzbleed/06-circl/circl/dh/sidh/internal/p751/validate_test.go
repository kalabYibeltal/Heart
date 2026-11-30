package p751

// Tests for the CIRCL 10923e8 validation port (HB_VALIDATE / DefenseConfig.Validate).
//   go test -count=1 -run 'Validat|E3' -v ./dh/sidh/internal/p751/
//   go test -run XXX -bench DecapsValidation -benchtime 100x ./dh/sidh/internal/p751/

import (
	"bytes"
	"crypto/rand"
	"math"
	"testing"

	. "github.com/cloudflare/circl/dh/sidh/internal/common"
)

func honestPubA(t testing.TB) (*[3]Fp2, []byte) {
	var pub [3]Fp2
	prv := make([]byte, params.A.SecretByteLen)
	_, _ = rand.Read(prv)
	prv[len(prv)-1] &= (1 << (params.A.SecretBitLen % 8)) - 1
	PublicKeyGenA(&pub, prv)
	return &pub, prv
}

func randSkB() []byte {
	sk := make([]byte, params.B.SecretByteLen)
	_, _ = rand.Read(sk)
	sk[len(sk)-1] &= (1 << (params.B.SecretBitLen % 8)) - 1
	return sk
}

// attackCt builds the Hertzbleed ciphertext points exactly as POC_ATTACK/sike_local.go does.
func attackCt(sk []byte, bit uint) *[3]Fp2 {
	cparam := params.InitCurve
	x0, x1, x2 := Prep_ct(&cparam, params.B.SecretBitLen, sk, bit, 1)
	return &[3]Fp2{x1, x0, x2} // Modify_PublicKey order
}

func pubPoints(pub *[3]Fp2) (ProjectiveCurveParameters, ProjectivePoint, ProjectivePoint, ProjectivePoint) {
	c := params.InitCurve
	RecoverCoordinateA(&c, &pub[0], &pub[1], &pub[2])
	return c, ProjectivePoint{X: pub[0], Z: params.OneFp2},
		ProjectivePoint{X: pub[1], Z: params.OneFp2}, ProjectivePoint{X: pub[2], Z: params.OneFp2}
}

// The integer e3 must equal upstream's float formula for all three SIKE parameter sets
// (B secret bit lengths 217/252/378 -> 137/159/239).
func TestE3MatchesFloat(t *testing.T) {
	for nbits, want := range map[uint]uint32{217: 137, 252: 159, 378: 239} {
		f := uint32(float64(int(nbits)+1) / math.Log2(3))
		if got := e3ForBits(nbits); got != want || f != want {
			t.Errorf("nbits=%d: int=%d float=%d want %d", nbits, got, f, want)
		}
	}
	if e3ForBits(params.B.SecretBitLen) != 239 {
		t.Fatal("p751 e3 != 239")
	}
}

// The port must agree with the probe (a line-by-line copy of upstream).
func TestValidationMatchesProbe(t *testing.T) {
	var cases []*[3]Fp2
	for i := 0; i < 3; i++ {
		p, _ := honestPubA(t)
		cases = append(cases, p)
	}
	for _, bit := range []uint{1, 2, 100} {
		cases = append(cases, attackCt(randSkB(), bit))
	}
	for i, pub := range cases {
		c, P, Q, R := pubPoints(pub)
		got := PublicKeyValidation(&c, &P, &Q, &R, params.B.SecretBitLen)
		want := probeValidate(pub)
		if (got == nil) != (want == nil) {
			t.Errorf("case %d: port=%v probe=%v", i, got, want)
		}
	}
}

// Honest input: validation on must give the same shared secret as validation off.
// Attack input: rejected, ss is random (differs between calls), counters move.
func TestValidationEndToEnd(t *testing.T) {
	ss := func(sk []byte, pub *[3]Fp2) []byte {
		out := make([]byte, 2*params.Bytelen)
		DeriveSecretB(out, sk, pub)
		return out
	}
	skB := randSkB()
	pub, _ := honestPubA(t)
	ref := ss(skB, pub)
	att := attackCt(skB, 2)
	attRef := ss(skB, att) // unvalidated: deterministic ladder output on the crafted point

	mustConfigure(t, DefenseConfig{Validate: true})
	s0 := GetDefenseStats()
	if got := ss(skB, pub); !bytes.Equal(got, ref) {
		t.Fatal("honest ct: shared secret changed under validation")
	}
	a1, a2 := ss(skB, att), ss(skB, att)
	if bytes.Equal(a1, a2) || bytes.Equal(a1, attRef) {
		t.Fatal("attack ct: expected fresh random ss on reject")
	}
	s1 := GetDefenseStats()
	if s1.ValidateOK-s0.ValidateOK != 1 || s1.ValidateReject-s0.ValidateReject != 2 {
		t.Fatalf("counters: ok +%d reject +%d, want +1 +2",
			s1.ValidateOK-s0.ValidateOK, s1.ValidateReject-s0.ValidateReject)
	}
	// Validation must compose with the other defenses (it runs before the ladder).
	mustConfigure(t, DefenseConfig{Validate: true, Stages: 14, Blind: true})
	if got := ss(skB, pub); !bytes.Equal(got, ref) {
		t.Fatal("honest ct: shared secret changed under validation+chunk+blind")
	}
}

// Reject every attack ct across many key bits and keys (stronger than the probe's 15).
func TestValidationRejectsAttackCts(t *testing.T) {
	n := 0
	for _, bit := range []uint{1, 2, 3, 5, 10, 50, 100, 200, 300, 376} {
		for trial := 0; trial < 3; trial++ {
			c, P, Q, R := pubPoints(attackCt(randSkB(), bit))
			if PublicKeyValidation(&c, &P, &Q, &R, params.B.SecretBitLen) == nil {
				t.Errorf("bit %d trial %d: attack ct ACCEPTED", bit, trial)
			}
			n++
		}
	}
	t.Logf("%d attack cts rejected", n)
}
