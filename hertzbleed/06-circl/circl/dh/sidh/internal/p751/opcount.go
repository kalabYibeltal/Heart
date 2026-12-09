// Hertzbleed defense project: F_p² operation counters for the masking cost estimate
// (masking_bench_test.go). Counting is compiled in only with `-tags hbcount`; in normal
// builds countOps is the constant false and the increments are removed by the compiler.
package p751

import "sync/atomic"

var opMul, opSqr, opInv uint64

// OpCounts returns (mul, sqr, inv) F_p² operation counts since the last ResetOpCounts.
// Always (0,0,0) unless built with -tags hbcount.
func OpCounts() (mul, sqr, inv uint64) {
	return atomic.LoadUint64(&opMul), atomic.LoadUint64(&opSqr), atomic.LoadUint64(&opInv)
}

// ResetOpCounts zeroes the counters.
func ResetOpCounts() {
	atomic.StoreUint64(&opMul, 0)
	atomic.StoreUint64(&opSqr, 0)
	atomic.StoreUint64(&opInv, 0)
}
