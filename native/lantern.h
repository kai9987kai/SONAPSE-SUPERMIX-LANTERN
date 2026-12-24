#ifndef LANTERN_H
#define LANTERN_H
#include <stdint.h>

/* Caller owns model, state, frame and output buffers. All are mutually disjoint,
   except that source and destination of save/load may coincide. For length zero
   a pointer may be NULL. Counts are bytes. A failure returns -1. */
int model_size(const uint8_t *model, uint32_t n);
int state_size(const uint8_t *model, uint32_t n);
int reset(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k);
int step(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k,
         const uint8_t *frame, uint32_t length);
int save(const uint8_t *model, uint32_t n, const uint8_t *state, uint32_t k,
         uint8_t *out, uint32_t length);
int load(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k,
         const uint8_t *in, uint32_t length);

/* Validate once per trace. Begin at reset, emit [action, state...] per step.
   The final state is returned in state. Invalid arguments leave state intact. */
int trace(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k,
          const uint8_t *frames, uint32_t length, uint8_t *out, uint32_t out_length);

/* For a host retaining immutable bytes after a successful reset. The model CRC
   is not rechecked here. Frame and state are checked at every call. Optional
   diagnostics output two signed int32 dots. See RUNTIME.md for scales. */
int advance(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k,
            const uint8_t *frame, uint32_t length, int32_t *diagnostics);
#endif
