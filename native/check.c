/* Independent streamed C99 checker for the LTV1 public-vector file.
   Allocations here belong to a test harness, never to inference. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lantern.h"

#define CHECK(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "Validation failed at %s:%d\n", __FILE__, __LINE__); \
        exit(1); \
    } \
} while (0)

static uint32_t number(FILE *file) {
    uint8_t b[4];
    CHECK(fread(b, 1, 4, file) == 4);
    return (uint32_t)b[0] | ((uint32_t)b[1] << 8) |
        ((uint32_t)b[2] << 16) | ((uint32_t)b[3] << 24);
}

static uint8_t *buffer(uint32_t n) {
    uint8_t *p = (uint8_t *)malloc(n ? n : 1);
    CHECK(p != NULL);
    return p;
}

static uint32_t check_record(FILE *file) {
    uint32_t n = number(file), k = number(file), ticks = number(file);
    uint32_t j, extent;
    uint8_t *m, *s, *f, *snapshot, *expected, *actual;
    CHECK(n >= 12 && n <= 6144 && k <= 32 && ticks >= 1 && ticks <= 65536);
    extent = ticks * (k+1);
    m = buffer(n); s = buffer(k); f = buffer(8*ticks);
    snapshot = buffer(k); expected = buffer(extent); actual = buffer(extent);
    CHECK(fread(m, 1, n, file) == n);
    CHECK(fread(f, 8, ticks, file) == ticks);
    CHECK(fread(expected, 1, extent, file) == extent);
    CHECK(model_size(m, n) == (int)n && state_size(m, n) == (int)k);
    for (j = 0; j < n; ++j) {
        m[j] ^= 1;
        CHECK(model_size(m, n) == -1);
        m[j] ^= 1;
        CHECK(model_size(m, j) == -1);
    }
    CHECK(reset(m, n, s, k) == 0);
    CHECK(save(m, n, s, k, snapshot, k) == 0);
    CHECK(load(m, n, s, k, snapshot, k+1) == -1);
    CHECK(step(m, n, s, k, NULL, 8) == -1);
    CHECK(trace(m, n, s, k, f, ticks*8, actual, extent-1) == -1);
    f[0] ^= 128;
    CHECK(step(m, n, s, k, f, 8) == -1);
    CHECK(trace(m, n, s, k, f, ticks*8, actual, extent) == -1);
    CHECK(memcmp(s, snapshot, k) == 0);
    f[0] ^= 128;
    CHECK(trace(m, n, s, k, f, 8*ticks, actual, extent) == 0);
    CHECK(memcmp(actual, expected, extent) == 0);
    CHECK(reset(m, n, s, k) == 0);
    for (j = 0; j < ticks; ++j) {
        uint8_t *e = expected + j*(k+1);
        CHECK(step(m, n, s, k, f+8*j, 8) == e[0]);
        CHECK(memcmp(s, e+1, k) == 0);
        if (j == ticks/2) {
            CHECK(save(m, n, s, k, snapshot, k) == 0);
            CHECK(reset(m, n, s, k) == 0);
            CHECK(load(m, n, s, k, snapshot, k) == 0);
            CHECK(memcmp(s, e+1, k) == 0);
        }
    }
    free(actual); free(expected); free(snapshot); free(f); free(s); free(m);
    return ticks;
}

int main(int argc, char **argv) {
    FILE *file;
    uint32_t count, i, ticks = 0;
    CHECK(argc == 2);
    file = fopen(argv[1], "rb");
    CHECK(file != NULL && number(file) == 0x3156544cU);
    count = number(file);
    CHECK(count > 0 && count <= 4096);
    for (i = 0; i < count; ++i) ticks += check_record(file);
    CHECK(fgetc(file) == EOF && !ferror(file));
    CHECK(fclose(file) == 0);
    printf("C99 parity: %u models, %u frames, all actions and state bytes\n",
           (unsigned)count, (unsigned)ticks);
    return 0;
}
