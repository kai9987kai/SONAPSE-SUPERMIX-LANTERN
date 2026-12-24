# Integer policy v1

The public tick is an eight-byte little-endian frame `<BbbbBBBb`. In order these are key k in 0..3, three votes in {-1,0,1}, validity (bit i iff vote i nonzero, no extra bits), legal (1 means output 0 only, 6 means output 1 or 2), previous command 0..2 and reward -1..1. Wait is 0. Signed minus maps to action 1 and plus to 2. Observation at reset has previous command and reward 0. Canonical frames only. Rejection must leave state unchanged.

Model header `<4sBBHI` is LNT1, type, flags, payload length and CRC32 (zlib over first eight bytes then payload). All payloads are int8 unless specified. Validate header, length, type, flags. Model identity via external SHA-256. All state bytes initially zero unless specified. Snapshot is exactly raw state. Validate length and ranges on load. Use signed int32 intermediates, integer division truncates toward zero, select lowest index on ties. No floating arithmetic.

Let v be sum of votes, n their nonzero count, s=sign(v), d=1 for legal=6 else 0, p=0 for prev=0 else +/-1 according to command, r=reward. Update state BEFORE readout on every tick, including waits. Decision score >=0 chooses 2 else 1, waits always choose 0.

## Types and payloads

- 0 random. Payload uint32 LE nonzero seed. State uint32 LE initialized from seed. Update xorshift32 (x ^= x<<13, x ^= x>>17, x ^= x<<5 using uint32) every tick. Score +1 if x&1 else -1.
- 1 majority. Payload single byte +1 or -1 as score. No state.
- 2 linear. No state. m=c=h=a=0. Uses linear heads below.
- 3 latch. No payload. State four int8 latches. If s!=0 store s at index k. Score state[k].
- 4 belief. No payload. Four int8 counters. Add v at index k saturated to [-7,7]. Score state[k].
- 5 summary. Four int8 counters plus two int8 recent signed codes initially 0. On s!=0 set counter[k]=clip(trunc(counter[k]/2)+v,-7,7), shift recent[1]=recent[0], recent[0]=s*(k+1). Read m=counter[k], c=sign(m), h=sign(recent[0]) if abs(recent[0])==k+1 else 0, a=same for recent[1]. Uses linear heads.
- 6 slots. See below. Uses linear heads.
- 7 Elman RNN, 8 finite-state RNN. See below.

Flags zero except type 6.

## Linear heads (2,5,6)

16 features F = [1,v,s,vote0,vote1,vote2,n,d,p,r,m,c,h,a,m*d,s*d].
Payload starts with 16 int8 policy coefficients. Score = dot(weights,F). Then two consecutive 18-int8 prediction heads, each over F extended by [u,m*u] where u is signed chosen action (0 for wait). Predict next frame majority sign and reward respectively, in Q6. Compute raw dots as diagnostics, predictions never alter state. Expose via optional native debug API if convenient. No prediction state in snapshot. Total 52 bytes for these heads.

## Slots (6)

Payload 52 bytes above then 6 signed admission weights W. State 3 slots each four bytes [tag, evidence, age, importance] where tag=k+1, evidence int8 in [-7,7], age uint8 capped 255, importance uint8 in 0..31. Empty all zero. Append uint32 LE xorshift state only for flag 4, initialized to 7331. Flags 0 learned, 1 FIFO, 2 clear every tick, 3 frozen, 4 random, 5 LRU, 6 no contradiction, 7 no prediction. For flag 2 zero state first. Increment age of every occupied slot each tick. Match by tag.

If s!=0 and flag!=3, update one slot. If matching, reuse. If absent choose first empty, else evict as follows. For flags 1 and 5 evict oldest, 4 advance xorshift and use x%3, others minimize 2*importance+abs(evidence)-age. For absent tag zero victim before writing. Set tag. Let old=evidence, clash=(old*s<0), residual=abs(v-old). Compute I=clip(dot(W,[1,n,abs(v),clash,residual,d]),0,31) unless flag in {1,4,5,7} then I=0. Evidence=clip((clash and flag!=6 ? 0 : old)+v,-7,7). Importance=I. Age=0 except FIFO matching update preserves incremented age. Read matching slot after update as m=evidence, c=sign(m), h=c*min(age,15), a=c*importance, all four zero if absent.

## Recurrence (7,8)

First byte H, 1..32 (type 8 restricted to 1..8). State H signed bytes in [-16,16]. Input X order is four key indicators, then four key-gated signs (s at k, 0 elsewhere), three votes, d,p,r (14 values total). Input elements scaled by 16. Each hidden row contains H+15 signed int8 weights. Compute dot over [16*X, previous state, 16], divide by 32 truncating toward zero then saturate [-16,16]. Type 8 further quantizes to -16 if <=-8, +16 if >=8 else 0 (3^H states). Update simultaneously. Policy row H+1 signed weights over [new state,16]. Score = dot. Finally two prediction rows H+2 weights over [new state,16,16*u] for next sign and reward, in Q5 weights, raw dot /512. No prediction state. Payload length 1+H*(H+15)+H+1+2*(H+2).
