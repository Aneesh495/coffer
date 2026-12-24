/*
 * Copyright (c) 2026 Aneesh Krishna
 * Licensed under the MIT License. See LICENSE for details.
 *
 * Unit Test Suite for C Fixed-Point Arithmetic Engine
 */

#include "fixed_point.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>

int main(void) {
    printf("[TEST] Running C fixed-point unit tests...\n");

    coffer_fp_t a, b;
    bool ok_a = coffer_fp_from_string("1250.50", &a);
    bool ok_b = coffer_fp_from_string("750.25", &b);
    assert(ok_a && ok_b);

    /* Addition */
    coffer_fp_t sum = coffer_fp_add(a, b);
    char buf[64];
    coffer_fp_to_string(sum, buf, sizeof(buf), 2);
    assert(strcmp(buf, "2000.75") == 0);

    /* Full precision must not divide by zero; minimum raw value is valid. */
    coffer_fp_t exact;
    assert(coffer_fp_from_string("1.234567890123456789", &exact));
    coffer_fp_to_string(exact, buf, sizeof(buf), 18);
    assert(strcmp(buf, "1.234567890123456789") == 0);
    coffer_fp_to_string(exact, buf, sizeof(buf), 99);
    assert(strcmp(buf, "1.234567890123456789") == 0);
    coffer_fp_t minimum = { -(__int128_t)(((__uint128_t)1 << 127) - 1) - 1 };
    coffer_fp_to_string(minimum, buf, sizeof(buf), 18);
    assert(strcmp(buf, "-170141183460469231731.687303715884105728") == 0);
    coffer_fp_to_string(minimum, buf, sizeof(buf), 2);
    assert(strcmp(buf, "-170141183460469231731.69") == 0);

    /* Subtraction */
    coffer_fp_t diff = coffer_fp_sub(a, b);
    coffer_fp_to_string(diff, buf, sizeof(buf), 2);
    assert(strcmp(buf, "500.25") == 0);

    /* Saturating Subtraction */
    coffer_fp_t sat = coffer_fp_sat_sub(b, a);
    assert(coffer_fp_is_zero(sat));

    /* Division */
    coffer_fp_t quot;
    bool div_ok = coffer_fp_div(a, b, &quot);
    assert(div_ok);
    assert(quot.raw == (a.raw / b.raw) * COFFER_FP_SCALE_FACTOR +
           (__int128_t)666777740753082305LL);
    coffer_fp_t numerator = {COFFER_FP_SCALE_FACTOR * 5};
    coffer_fp_t denominator = {COFFER_FP_SCALE_FACTOR * 2};
    assert(coffer_fp_div(numerator, denominator, &quot));
    assert(quot.raw == COFFER_FP_SCALE_FACTOR * 2 + COFFER_FP_SCALE_FACTOR / 2);
    numerator.raw = -numerator.raw;
    assert(coffer_fp_div(numerator, denominator, &quot));
    assert(quot.raw == -(COFFER_FP_SCALE_FACTOR * 2 + COFFER_FP_SCALE_FACTOR / 2));
    assert(coffer_fp_div(minimum, minimum, &quot));
    assert(quot.raw == COFFER_FP_SCALE_FACTOR);
    coffer_fp_t one = {1};
    assert(!coffer_fp_div(minimum, one, &quot));
    assert(quot.raw == COFFER_FP_SCALE_FACTOR);

    /* Balance Verification */
    coffer_fp_t debits[2] = { a, b };
    coffer_fp_t credits[1] = { sum };
    assert(coffer_fp_verify_balance(debits, 2, credits, 1));

    printf("[TEST] C fixed-point unit tests passed cleanly.\n");
    return 0;
}
