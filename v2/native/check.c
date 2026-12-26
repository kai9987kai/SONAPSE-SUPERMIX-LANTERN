/* Public-vector checker. Allocations and file I/O belong to this test host. */
#include "engine.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "failure at line %d\n", __LINE__); exit(1); } } while (0)

static int get16(FILE *file) {
    int a = fgetc(file), b = fgetc(file);
    CHECK(a >= 0 && b >= 0);
    return a+256*b;
}

static uint8_t *get(FILE *file, int size) {
    uint8_t *buf = malloc((size_t)size);
    CHECK(buf && fread(buf, 1, (size_t)size, file) == (size_t)size);
    return buf;
}

int main(int argc, char **argv) {
    FILE *file;
    int n, count = 0, ticks = 0;
    CHECK(argc == 2);
    file = fopen(argv[1], "rb");
    CHECK(file != NULL);
    while ((n = fgetc(file)) != EOF) {
        int k = get16(file), length = get16(file), i, j, stride = k+13;
        uint8_t *m, *f, *expected, *actual;
        uint8_t state[12], snapshot[12], scratch[12], diag[12], bad[8] = {0};
        CHECK(n >= 12 && n <= 70 && k <= 12 && length > 0 && length < 4096);
        m = get(file, n);
        f = get(file, 8*length);
        expected = get(file, stride*length);
        actual = malloc((size_t)(stride*length));
        CHECK(actual && state_size(m, n) == k);
        CHECK(trace(m, n, state, k, f, length*8, actual, stride*length) == 0);
        CHECK(!memcmp(actual, expected, (size_t)(stride*length)));
        CHECK(!memcmp(state, expected+(length-1)*stride+1, (size_t)k));
        CHECK(reset(m, n, state, k) == 0);
        for (i = 0; i < length; ++i) {
            const uint8_t *ref = expected+stride*i;
            memcpy(snapshot, state, (size_t)k);
            CHECK(load(m, n, scratch, k, snapshot, k) == 0);
            CHECK(step(m, n, scratch, k, f+8*i, 8, diag, 12) == ref[0]);
            CHECK(!memcmp(scratch, ref+1, (size_t)k));
            CHECK(!memcmp(diag, ref+1+k, 12));
            CHECK(step(m, n, state, k, f+8*i, 8, diag, 12) == ref[0]);
            CHECK(!memcmp(state, scratch, (size_t)k));
        }
        memcpy(snapshot, state, (size_t)k);
        memset(diag, 0x55, 12);
        CHECK(step(m, n, state, k, bad, 8, diag, 12) == -1);
        CHECK(step(m, n, state, k, f, 7, diag, 12) == -1);
        CHECK(step(m, n, state, k, f, 8, diag, 11) == -1);
        CHECK(step(m, n, state, k, NULL, 8, diag, 12) == -1);
        CHECK(trace(m, n, state, k, f, UINT32_MAX-7, actual, 0) == -1);
        CHECK(trace(m, n, state, k, f, length*8, actual, stride*length-1) == -1);
        CHECK(load(m, n, state, k, snapshot, k+1) == -1);
        for (j = 0; j < 12; ++j) CHECK(diag[j] == 0x55);
        for (j = 0; j < n; ++j) {
            m[j] ^= 1;
            CHECK(reset(m, n, state, k) == -1);
            CHECK(state_size(m, n) == -1);
            m[j] ^= 1;
        }
        CHECK(!memcmp(snapshot, state, (size_t)k));
        ++count;
        ticks += length;
        free(actual);
        free(expected);
        free(f);
        free(m);
    }
    CHECK(!ferror(file) && count > 0);
    fclose(file);
    printf("%d models, %d steps and snapshot continuations matched\n", count, ticks);
    return 0;
}
