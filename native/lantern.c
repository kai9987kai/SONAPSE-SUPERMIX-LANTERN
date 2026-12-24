#include "lantern.h"
#include <stddef.h>
#include <limits.h>

#if CHAR_BIT != 8 || INT_MAX < 2147483647
#error LANTERN needs octets and at least 32-bit int
#endif

/* Use byte reads throughout. No signed char assumptions, unaligned integer
   accesses, signed shifts or out-of-range conversions to signed types. */
static int signed8(uint8_t v) { return v < 128 ? (int)v : (int)v - 256; }
static int signum(int x) { return (x > 0) - (x < 0); }
static int absval(int x) { return x < 0 ? -x : x; }
static int clip(int x, int lo, int hi) { return x < lo ? lo : x > hi ? hi : x; }
static int direction(int a) { return a == 0 ? 0 : a == 1 ? -1 : 1; }

static uint32_t read32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8)
        | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void write32(uint8_t *p, uint32_t x) {
    p[0] = (uint8_t)x; p[1] = (uint8_t)(x >> 8);
    p[2] = (uint8_t)(x >> 16); p[3] = (uint8_t)(x >> 24);
}

static uint32_t random32(uint8_t *p) {
    uint32_t x = read32(p);
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    write32(p, x);
    return x;
}

static uint32_t checksum(const uint8_t *m, uint32_t n) {
    uint32_t crc = UINT32_MAX;
    uint32_t i;
    int b;
    for (i = 0; i < n; ++i) {
        if (i == 8) i = 12;
        if (i >= n) break;
        crc ^= m[i];
        for (b = 0; b < 8; ++b) {
            crc = (crc >> 1) ^ ((crc & 1u) ? UINT32_C(0xedb88320) : 0u);
        }
    }
    return ~crc;
}

static int shape(const uint8_t *m, uint32_t n) {
    int h;
    if (!m || n < 12 || n > 6144 || m[0] != 'L' || m[1] != 'N' ||
        m[2] != 'T' || m[3] != '1' || (uint32_t)(12 + m[6] + 256 * m[7]) != n ||
        (m[4] != 6 && m[5] != 0)) return -1;
    switch (m[4]) {
    case 0: return n == 16 && read32(m+12) != 0 ? 4 : -1;
    case 1: return n == 13 && absval(signed8(m[12])) == 1 ? 0 : -1;
    case 2: return n == 64 ? 0 : -1;
    case 3: case 4: return n == 12 ? 4 : -1;
    case 5: return n == 64 ? 6 : -1;
    case 6: return n == 70 && m[5] <= 7 ? (m[5] == 4 ? 16 : 12) : -1;
    case 7: case 8:
        if (n < 13) return -1;
        h = m[12];
        if (h < 1 || h > (m[4] == 8 ? 8 : 32)) return -1;
        return n == (uint32_t)(18 + h*(h+18)) ? h : -1;
    default: return -1;
    }
}

int state_size(const uint8_t *m, uint32_t n) {
    int k = shape(m, n);
    if (k < 0 || checksum(m, n) != read32(m+8)) return -1;
    return k;
}

int model_size(const uint8_t *m, uint32_t n) {
    return state_size(m, n) < 0 ? -1 : (int)n;
}

static int valid_frame(const uint8_t *f, uint32_t length) {
    int mask = 0, i;
    if (!f || length != 8 || f[0] > 3 || !(f[5] == 1 || f[5] == 6) ||
        f[6] > 2 || absval(signed8(f[7])) > 1) return 0;
    for (i = 0; i < 3; ++i) {
        if (absval(signed8(f[i+1])) > 1) return 0;
        if (f[i+1]) mask |= 1 << i;
    }
    return f[4] == mask;
}

static int valid_state(const uint8_t *m, const uint8_t *s, uint32_t k) {
    uint32_t i;
    int seen = 0;
    if (!s && k) return 0;
    switch (m[4]) {
    case 0: return read32(s) != 0;
    case 3: case 4: case 5:
        for (i = 0; i < k; ++i) {
            if (absval(signed8(s[i])) > (i >= 4 ? 4 : m[4] == 3 ? 1 : 7)) return 0;
        }
        return 1;
    case 6:
        for (i = 0; i < 12; i += 4) {
            if (s[i] == 0) {
                if (s[i+1] || s[i+2] || s[i+3]) return 0;
                continue;
            }
            if (s[i] > 4 || (seen & (1 << s[i])) ||
                absval(signed8(s[i+1])) > 7 || s[i+3] > 31) return 0;
            seen |= 1 << s[i];
        }
        return m[5] != 4 || read32(s+12) != 0;
    case 7: case 8:
        for (i = 0; i < k; ++i) {
            int x = absval(signed8(s[i]));
            if (x > 16 || (m[4] == 8 && x != 0 && x != 16)) return 0;
        }
        return 1;
    default: return k == 0;
    }
}

int reset(const uint8_t *m, uint32_t n, uint8_t *s, uint32_t k) {
    uint32_t i;
    if ((!s && k) || k > 32 || state_size(m, n) != (int)k) return -1;
    for (i = 0; i < k; ++i) s[i] = 0;
    if (m[4] == 0) write32(s, read32(m+12));
    if (m[4] == 6 && m[5] == 4) write32(s+12, 7331);
    return 0;
}

int save(const uint8_t *m, uint32_t n, const uint8_t *s, uint32_t k,
         uint8_t *out, uint32_t length) {
    uint32_t i;
    if (length != k || (!out && k) || k > 32 ||
        state_size(m, n) != (int)k || !valid_state(m, s, k)) return -1;
    for (i = 0; i < k; ++i) out[i] = s[i];
    return 0;
}

int load(const uint8_t *m, uint32_t n, uint8_t *s, uint32_t k,
         const uint8_t *in, uint32_t length) {
    if (length != k) return -1;
    return save(m, n, in, k, s, length);
}

/* Unused diagnostics are still evaluated so all timed learned policies pay
   for the prediction heads. */
static void predictions(int next, int reward, int32_t *diag) {
    if (diag) {
        diag[0] = (int32_t)next;
        diag[1] = (int32_t)reward;
    } else {
        volatile int a = next;
        volatile int b = reward;
        (void)a; (void)b;
    }
}

static int dot(const uint8_t *w, const int *x, int n) {
    int j, acc = 0;
    for (j = 0; j < n; ++j) acc += signed8(w[j]) * x[j];
    return acc;
}

static int choose(int score, int d) {
    return d ? 1 + (score >= 0) : 0;
}

static int recurrent(const uint8_t *m, uint8_t *s, const uint8_t *f,
                     int sig, int d, int32_t *diag) {
    int h = m[12], i, j, a;
    int x[47];
    const uint8_t *w = m + 13;
    for (i = 0; i < 4; ++i) {
        x[i] = 16 * (f[0] == i);
        x[4+i] = sig * x[i];
    }
    for (i = 0; i < 3; ++i) x[8+i] = 16 * signed8(f[i+1]);
    x[11] = 16 * d;
    x[12] = 16 * direction(f[6]);
    x[13] = 16 * signed8(f[7]);
    for (i = 0; i < h; ++i) x[14+i] = signed8(s[i]);
    x[14+h] = 16;
    for (i = 0; i < h; ++i) {
        int z = clip(dot(w, x, 15+h) / 32, -16, 16);
        if (m[4] == 8) z = 16 * ((z >= 8) - (z <= -8));
        s[i] = (uint8_t)z;
        w += 15+h;
    }
    for (j = 0; j < h; ++j) x[j] = signed8(s[j]);
    x[h] = 16;
    a = choose(dot(w, x, h+1), d);
    w += h+1;
    x[h+1] = 16 * direction(a);
    predictions(dot(w, x, h+2), dot(w+h+2, x, h+2), diag);
    return a;
}

static int victim(uint8_t *s, int flag) {
    int i, best = 0, minimum = INT_MAX;
    for (i = 0; i < 12; i += 4) if (s[i] == 0) return i;
    if (flag == 4) return 4 * (int)(random32(s+12) % 3u);
    for (i = 0; i < 12; i += 4) {
        int score = -s[i+2];
        if (flag != 1 && flag != 5) score += 2*s[i+3] + absval(signed8(s[i+1]));
        if (score < minimum) { best = i; minimum = score; }
    }
    return best;
}

static void slots(const uint8_t *m, uint8_t *s, int tag, int *x) {
    int i, idx = -1, flag = m[5], v = x[1], sig = x[2];
    if (flag == 2) for (i = 0; i < 12; ++i) s[i] = 0;
    for (i = 0; i < 12; i += 4) {
        if (s[i] && s[i+2] < 255) ++s[i+2];
        if (s[i] == tag) idx = i;
    }
    if (sig && flag != 3) {
        int old, clash, importance = 0;
        if (idx < 0) {
            idx = victim(s, flag);
            s[idx] = (uint8_t)tag;
            s[idx+1] = s[idx+2] = s[idx+3] = 0;
        }
        old = signed8(s[idx+1]);
        clash = old*sig < 0;
        if (flag != 1 && flag != 4 && flag != 5 && flag != 7) {
            int w[6] = {1, x[6], absval(v), clash, absval(v-old), x[7]};
            importance = clip(dot(m+64, w, 6), 0, 31);
        }
        s[idx+1] = (uint8_t)clip((clash && flag != 6 ? 0 : old)+v, -7, 7);
        if (flag != 1) s[idx+2] = 0;
        s[idx+3] = (uint8_t)importance;
    }
    if (idx >= 0) {
        x[10] = signed8(s[idx+1]);
        x[11] = signum(x[10]);
        x[12] = x[11] * clip(s[idx+2], 0, 15);
        x[13] = x[11] * s[idx+3];
    }
}

static int linear(const uint8_t *m, uint8_t *s, const uint8_t *f,
                  int v, int sig, int d, int32_t *diag) {
    int k = f[0], i, a;
    int x[18] = {1, v, sig, signed8(f[1]), signed8(f[2]), signed8(f[3]),
        (f[1]!=0)+(f[2]!=0)+(f[3]!=0), d, direction(f[6]), signed8(f[7])};
    if (m[4] == 6) {
        slots(m, s, k+1, x);
    } else if (m[4] == 5) {
        if (sig) {
            s[k] = (uint8_t)clip(signed8(s[k])/2+v, -7, 7);
            s[5] = s[4]; s[4] = (uint8_t)(sig*(k+1));
        }
        x[10] = signed8(s[k]);
        x[11] = signum(x[10]);
        for (i = 0; i < 2; ++i) {
            int recent = signed8(s[4+i]);
            if (absval(recent) == k+1) x[12+i] = signum(recent);
        }
    }
    x[14] = x[10] * d;
    x[15] = sig * d;
    a = choose(dot(m+12, x, 16), d);
    x[16] = direction(a);
    x[17] = x[10] * x[16];
    predictions(dot(m+28, x, 18), dot(m+46, x, 18), diag);
    return a;
}

static int tick(const uint8_t *m, uint8_t *s, const uint8_t *f, int32_t *diag) {
    int v = signed8(f[1])+signed8(f[2])+signed8(f[3]);
    int sig = signum(v), k = f[0], d = f[5] == 6;
    if (diag) diag[0] = diag[1] = 0;
    switch (m[4]) {
    case 0: return choose((random32(s) & 1u) ? 1 : -1, d);
    case 1: return choose(signed8(m[12]), d);
    case 3:
        if (sig) s[k] = (uint8_t)sig;
        return choose(signed8(s[k]), d);
    case 4:
        s[k] = (uint8_t)clip(signed8(s[k])+v, -7, 7);
        return choose(signed8(s[k]), d);
    case 7: case 8: return recurrent(m, s, f, sig, d, diag);
    default: return linear(m, s, f, v, sig, d, diag);
    }
}

int advance(const uint8_t *m, uint32_t n, uint8_t *s, uint32_t k,
            const uint8_t *f, uint32_t length, int32_t *diag) {
    if (k > 32 || shape(m, n) != (int)k || !valid_frame(f, length) ||
        !valid_state(m, s, k)) return -1;
    return tick(m, s, f, diag);
}

int step(const uint8_t *m, uint32_t n, uint8_t *s, uint32_t k,
         const uint8_t *f, uint32_t length) {
    if (state_size(m, n) < 0) return -1;
    return advance(m, n, s, k, f, length, NULL);
}

int trace(const uint8_t *m, uint32_t n, uint8_t *s, uint32_t k,
          const uint8_t *frames, uint32_t length, uint8_t *out, uint32_t out_length) {
    uint32_t i, j;
    if (k > 32 || length % 8 || length/8 > UINT32_MAX/(k+1) ||
        out_length != length/8*(k+1) || (length && (!frames || !out))) return -1;
    for (i = 0; i < length; i += 8) if (!valid_frame(frames+i, 8)) return -1;
    if (reset(m, n, s, k)) return -1;
    for (i = 0; i < length; i += 8) {
        *out++ = (uint8_t)tick(m, s, frames+i, NULL);
        for (j = 0; j < k; ++j) *out++ = s[j];
    }
    return 0;
}
