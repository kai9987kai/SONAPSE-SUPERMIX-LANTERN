#include "engine.h"
#include <limits.h>

#if CHAR_BIT != 8 || INT_MAX < 2147483647
#error LANTERN 2 needs octets and 32-bit int or wider
#endif

enum { S3, P4, P6, NOW, LAST, SUM, LEAK, TRUST, RULE, CUE, ECHO, MUTE, INVERT };
typedef uint8_t byte;

static int s8(byte x) { return x < 128 ? x : (int)x - 256; }
static int s4(int x) { return (x & 7) - (x & 8); }
static int sign(int x) { return (x > 0) - (x < 0); }
static int mag(int x) { return x < 0 ? -x : x; }
static int limit(int x, int lo, int hi) { return x < lo ? lo : x > hi ? hi : x; }
static int pol(int x) { return x ? 2*x - 3 : 0; }
static int code(int x) { return x ? (x+3)/2 : 0; }

static void put32(byte *b, uint32_t x) {
    b[0] = (byte)x;
    b[1] = (byte)(x >> 8);
    b[2] = (byte)(x >> 16);
    b[3] = (byte)(x >> 24);
}

int state_size(const byte *m, uint32_t n) {
    int a, payload, bit;
    uint32_t i, crc = UINT32_MAX, check;
    if (!m || n < 12 || n > 70 || m[0] != 'L' || m[1] != 'N' || m[2] != 'T' ||
        m[3] != '2' || m[4] > INVERT || m[5] || m[7] || n != 12u + m[6]) return -1;
    a = m[4];
    payload = a <= P6 ? 58 : a == NOW || a == LEAK ? 52 : a >= CUE ? 16 : 0;
    if (m[6] != payload) return -1;
    check = (uint32_t)m[8] | (uint32_t)m[9] << 8 | (uint32_t)m[10] << 16 | (uint32_t)m[11] << 24;
    for (i = 0; i < n; ++i) {
        if (i >= 8 && i < 12) continue;
        crc ^= m[i];
        for (bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? UINT32_C(0xedb88320) : 0u);
    }
    if (~crc != check) return -1;
    return a == NOW ? 0 : a == LAST || a == SUM ? 6 : a == LEAK ? 8 : 12;
}

static int valid_frame(const byte *f) {
    int i, mask = 0;
    if (f[0] >= 6 || (f[5] != 1 && f[5] != 6) || f[6] > 2 || mag(s8(f[7])) > 1)
        return 0;
    for (i = 0; i < 3; ++i) {
        if (mag(s8(f[1+i])) > 1) return 0;
        if (f[1+i]) mask |= 1 << i;
    }
    return mask == f[4];
}

static int tag(int a, const byte *p) { return a == S3 ? p[0] : p[0] & 7; }
static int evidence(int a, const byte *p) { return a == S3 ? s8(p[1]) : s4(p[0] >> 3); }
static int priority(int a, const byte *p) { return a == P6 ? p[1] >> 3 : p[3-a]; }
static int age(int a, const byte *p) {
    return a == P6 ? (p[0] >> 7) | ((p[1] & 7) << 1) : p[2-a];
}

static int valid_state(int a, const byte *s) {
    int i, t, j, tags = 0;
    if (a <= P6) {
        for (i = 0; i < 12; i += 4-a) {
            t = tag(a, s+i);
            if (t == 0) {
                for (j = 0; j < 4-a; ++j) if (s[i+j]) return 0;
                continue;
            }
            if (t > 6 || (tags & (1 << t)) || mag(evidence(a, s+i)) > 7 ||
                priority(a, s+i) > 31 || (a == P4 && (s[i] & 128))) return 0;
            tags |= 1 << t;
        }
    } else if (a >= TRUST) {
        for (i = 0; i < 12; i += 2) {
            int x = s[i], y = s[i+1];
            if (s4(x) == -8 || s4(x >> 4) == -8 || (y & 3) == 3 ||
                (y & 12) == 12 || (y & 48) == 48 || ((x >> 4) && (!(y & 48) || !(y >> 6))) ||
                ((y >> 6) && !(y & 3))) return 0;
        }
    } else if (a != NOW) {
        for (i = 0; i < 6; ++i) if (mag(s8(s[i])) > (a == LAST ? 1 : 7)) return 0;
        if (a == LEAK && (mag(s8(s[6])) > 6 || mag(s8(s[7])) > 6)) return 0;
    }
    return 1;
}

static int shape(const byte *m, uint32_t n, const byte *s, uint32_t k) {
    return (!k || s) && k <= 12 && state_size(m, n) == (int)k;
}

int reset(const byte *m, uint32_t n, byte *s, uint32_t k) {
    uint32_t i;
    if (!shape(m, n, s, k)) return -1;
    for (i = 0; i < k; ++i) s[i] = 0;
    return 0;
}

int load(const byte *m, uint32_t n, byte *s, uint32_t k, const byte *src, uint32_t len) {
    uint32_t i;
    if (!shape(m, n, s, k) || k != len || (k && !src) || !valid_state(m[4], src)) return -1;
    for (i = 0; i < k; ++i) s[i] = src[i];
    return 0;
}

/* No temporary record array. Update age in place before choosing a victim. */
static void slots(int a, const byte *w, byte *s, int *x, int key) {
    int i, j = -1, empty = -1, victim = 0, best = INT_MAX;
    int v = x[1], cap = a == P6 ? 15 : 255;
    for (i = 0; i < 12; i += 4-a) {
        byte *p = s+i;
        int t = tag(a, p), h, keep;
        if (!t) {
            if (empty < 0) empty = i;
            continue;
        }
        h = limit(age(a, p)+1, 0, cap);
        if (a == P6) {
            p[0] = (byte)((p[0] & 127) | ((h & 1) << 7));
            p[1] = (byte)((p[1] & 248) | (h >> 1));
        } else p[2-a] = (byte)h;
        if (t == key+1) j = i;
        keep = 2*priority(a, p) + mag(evidence(a, p)) - h;
        if (keep < best) { best = keep; victim = i; }
    }
    if (v) {
        int old = j >= 0 ? evidence(a, s+j) : 0;
        int clash = old*v < 0, value = limit((clash ? 0 : old)+v, -7, 7);
        int strength = limit(s8(w[52]) + x[6]*s8(w[53]) + mag(v)*s8(w[54]) +
                clash*s8(w[55]) + mag(v-old)*s8(w[56]) + x[7]*s8(w[57]), 0, 31);
        if (j < 0) j = empty >= 0 ? empty : victim;
        if (a == S3) {
            s[j] = (byte)(key+1);
            s[j+1] = (byte)value;
        } else s[j] = (byte)((key+1) | (((byte)value & 15) << 3));
        if (a == P6) s[j+1] = (byte)(strength << 3);
        else {
            s[j+2-a] = 0;
            s[j+3-a] = (byte)strength;
        }
    }
    if (j >= 0) {
        x[10] = evidence(a, s+j);
        x[11] = sign(x[10]);
        x[12] = x[11]*limit(age(a, s+j), 0, 15);
        x[13] = x[11]*priority(a, s+j);
    }
}

static int dot(const byte *w, const int *x, int n) {
    int i, sum = 0;
    for (i = 0; i < n; ++i) sum += s8(w[i])*x[i];
    return sum;
}

static int linear(int a, const byte *w, byte *s, const byte *f, byte *diag, int v) {
    int k = f[0], d = f[5] == 6, score;
    int x[18] = {1, v, sign(v), s8(f[1]), s8(f[2]), s8(f[3]),
                 !!f[1]+!!f[2]+!!f[3], d, pol(f[6]), s8(f[7])};
    if (a <= P6) slots(a, w, s, x, k);
    else if (a == LEAK) {
        int i;
        if (v) {
            s[k] = (byte)limit(s8(s[k])/2+v, -7, 7);
            s[7] = s[6];
            s[6] = (byte)(sign(v)*(k+1));
        }
        x[10] = s8(s[k]);
        x[11] = sign(x[10]);
        for (i = 0; i < 2; ++i) {
            int t = s8(s[6+i]);
            x[12+i] = mag(t) == k+1 ? sign(t) : 0;
        }
    }
    x[14] = x[10]*d;
    x[15] = x[2]*d;
    score = dot(w, x, 16);
    x[16] = (score >= 0 ? 1 : -1)*d;
    x[17] = x[10]*x[16];
    put32(diag+4, (uint32_t)dot(w+16, x, 18));
    put32(diag+8, (uint32_t)dot(w+34, x, 18));
    return score;
}

static int credit(int a, const byte *w, byte *p, const byte *f, int v) {
    int m = s4(p[0]), post = s4(p[0] >> 4), last = pol(p[1] & 3);
    int pending = pol((p[1] >> 2) & 3), ack = pol((p[1] >> 4) & 3), n = p[1] >> 6;
    int r = s8(f[7]), score;
    if (r && pending) {
        if (a != MUTE && a != CUE) {
            ack = pending*r*(a == INVERT ? -1 : 1);
            post = n = 0;
        }
        pending = 0;
    }
    if (v) {
        last = sign(v);
        m = limit(m+v, -7, 7);
        if (n < 3) ++n;
        if (ack) post = limit(post+v, -7, 7);
    }
    if (a == TRUST) score = ack ? ack : m;
    else if (a == RULE) score = ack ? 2*ack+post : m;
    else if (ack) {
        int x[10] = {ack, post, sign(post), n ? last : 0, ack*n, ack*mag(post),
                     sign(m), m, sign(post)*n, post*n};
        score = dot(w+6, x, 10);
    } else {
        int x[6] = {sign(m), m, last, last*n, sign(m)*n, m*n};
        score = dot(w, x, 6);
    }
    if (f[5] == 6) pending = score >= 0 ? 1 : -1;
    p[0] = (byte)(((byte)m & 15) | (((byte)post & 15) << 4));
    p[1] = (byte)(code(last) | (code(pending) << 2) | (code(ack) << 4) | (n << 6));
    return score;
}

static int tick(const byte *m, byte *s, const byte *f, byte *diag) {
    int a = m[4], k = f[0], v = s8(f[1])+s8(f[2])+s8(f[3]), score;
    put32(diag+4, 0);
    put32(diag+8, 0);
    if (a >= TRUST) score = credit(a, m+12, s+2*k, f, v);
    else if (a == LAST || a == SUM) {
        score = a == LAST ? (v ? sign(v) : s8(s[k])) : limit(s8(s[k])+v, -7, 7);
        s[k] = (byte)score;
    } else score = linear(a, m+12, s, f, diag, v);
    put32(diag, (uint32_t)score);
    return f[5] == 6 ? (score >= 0 ? 2 : 1) : 0;
}

int step(const byte *m, uint32_t n, byte *s, uint32_t k, const byte *f,
         uint32_t len, byte *diag, uint32_t d) {
    if (!shape(m, n, s, k) || !f || len != 8 || !diag || d != 12 ||
        !valid_frame(f) || !valid_state(m[4], s)) return -1;
    return tick(m, s, f, diag);
}

int trace(const byte *m, uint32_t n, byte *s, uint32_t k, const byte *f,
          uint32_t len, byte *out, uint32_t size) {
    uint32_t i, j;
    if (!shape(m, n, s, k) || len % 8 || (len && (!f || !out)) ||
        len/8 > UINT32_MAX/(k+13) || size != (len/8)*(k+13)) return -1;
    for (i = 0; i < len; i += 8) if (!valid_frame(f+i)) return -1;
    for (j = 0; j < k; ++j) s[j] = 0;
    for (i = 0; i < len; i += 8) {
        out[0] = (byte)tick(m, s, f+i, out+k+1);
        for (j = 0; j < k; ++j) out[j+1] = s[j];
        out += k+13;
    }
    return 0;
}
