#pragma once
// Eight floats at once. Intel and AMD processors have them as AVX2. Apple Silicon and other ARM processors do the same
// with two halves of four, under the same names, so Engine.h is written once.
/** Keeps a function out of the loops around it, so that it is compiled the same in every caller. */
#ifdef _MSC_VER
#define FELT_APART __declspec(noinline)
#else
#define FELT_APART __attribute__((noinline))
#endif

#if defined(__aarch64__) || defined(_M_ARM64)
#include <arm_neon.h>
#include <cstdint>

namespace felt {
struct f256 { float32x4_t a, b; };
inline f256 zero8() { return {vdupq_n_f32(0), vdupq_n_f32(0)}; }
inline f256 all8(float x) { return {vdupq_n_f32(x), vdupq_n_f32(x)}; }
inline f256 load8(const float* p) { return {vld1q_f32(p), vld1q_f32(p + 4)}; }
inline void store8(float* p, f256 v) { vst1q_f32(p, v.a); vst1q_f32(p + 4, v.b); }
inline f256 mul8(f256 x, f256 y) { return {vmulq_f32(x.a, y.a), vmulq_f32(x.b, y.b)}; }
inline f256 madd8(f256 x, f256 y, f256 z) { return {vfmaq_f32(z.a, x.a, y.a), vfmaq_f32(z.b, x.b, y.b)}; }                         // x * y + z, rounded once
inline f256 msub8(f256 x, f256 y, f256 z) { return {vfmaq_f32(vnegq_f32(z.a), x.a, y.a), vfmaq_f32(vnegq_f32(z.b), x.b, y.b)}; }   // x * y - z
inline float sum(f256 v) {
    // In the same order as below, so that both give the same number.
    const float32x4_t q = vaddq_f32(v.a, v.b);
    const float32x2_t h = vadd_f32(vget_low_f32(q), vget_high_f32(q));
    return vget_lane_f32(h, 0) + vget_lane_f32(h, 1);
}
inline f256 ints8(const int16_t* p) { const int16x8_t v = vld1q_s16(p); return {vcvtq_f32_s32(vmovl_s16(vget_low_s16(v))), vcvtq_f32_s32(vmovl_s16(vget_high_s16(v)))}; }
/** The sums of the even and of the odd ones. */
inline void pairs(f256 v, float& x, float& y) {
    const float32x4_t q = vaddq_f32(v.a, v.b); const float32x2_t h = vadd_f32(vget_low_f32(q), vget_high_f32(q));
    x = vget_lane_f32(h, 0); y = vget_lane_f32(h, 1);
}
/** Numbers too small to hear count as zero. They would slow every sum. */
inline void dropTiny() {
    uint64_t state;
    __asm__ __volatile__("mrs %0, fpcr" : "=r"(state));
    __asm__ __volatile__("msr fpcr, %0" : : "r"(state | (1ull << 24)));
}
}
#else
#include <immintrin.h>

namespace felt {
using f256 = __m256;
inline f256 zero8() { return _mm256_setzero_ps(); }
inline f256 all8(float x) { return _mm256_set1_ps(x); }
inline f256 load8(const float* p) { return _mm256_load_ps(p); }
inline void store8(float* p, f256 v) { _mm256_store_ps(p, v); }
inline f256 mul8(f256 x, f256 y) { return _mm256_mul_ps(x, y); }
inline f256 madd8(f256 x, f256 y, f256 z) { return _mm256_fmadd_ps(x, y, z); }
inline f256 msub8(f256 x, f256 y, f256 z) { return _mm256_fmsub_ps(x, y, z); }
inline float sum(f256 v) {
    __m128 q = _mm_add_ps(_mm256_castps256_ps128(v), _mm256_extractf128_ps(v, 1));
    q = _mm_add_ps(q, _mm_movehl_ps(q, q));
    return _mm_cvtss_f32(_mm_add_ss(q, _mm_shuffle_ps(q, q, 1)));
}
inline f256 ints8(const int16_t* p) { return _mm256_cvtepi32_ps(_mm256_cvtepi16_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i*>(p)))); }
/** The sums of the even and of the odd ones. */
inline void pairs(f256 v, float& x, float& y) {
    __m128 q = _mm_add_ps(_mm256_castps256_ps128(v), _mm256_extractf128_ps(v, 1));
    q = _mm_add_ps(q, _mm_movehl_ps(q, q));
    x = _mm_cvtss_f32(q); y = _mm_cvtss_f32(_mm_shuffle_ps(q, q, 1));
}
/** Numbers too small to hear count as zero. They would slow every sum. */
inline void dropTiny() { _mm_setcsr(_mm_getcsr() | 0x8040); }
}
#endif
