#ifndef LANTERN2_ENGINE_H
#define LANTERN2_ENGINE_H
#include <stdint.h>

/* Non-overlapping caller-owned buffers (except exact self-load), lengths in bytes.
   Return -1 for invalid inputs, leaving state and output untouched. No allocation. */
int state_size(const uint8_t *model, uint32_t n);
int reset(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k);
int load(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k,
         const uint8_t *snapshot, uint32_t length);
/* Return action 0..2 and write three little-endian int32 values to diag
   (score, raw Q6 vote and reward forecasts, zero for absent heads). */
int step(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k,
         const uint8_t *frame, uint32_t length, uint8_t *diag, uint32_t d);
/* Validate model and all frames once, start at reset, write one record per tick
   [action (1), post-step state (k), diagnostics (12)]. */
int trace(const uint8_t *model, uint32_t n, uint8_t *state, uint32_t k,
          const uint8_t *frames, uint32_t length, uint8_t *out, uint32_t size);
#endif
