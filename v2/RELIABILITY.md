# Feedback reliability · separate sensitivity analysis

This descriptive extension follows the main study. The stress screens motivated it. It does not change the protocol, thresholds, model selection or fits, and cannot count as an independent replication. The two assumptions are independent changes in the correct signs and independent errors in delivered receipt signs. Bursts of sensor failure violate a different assumption. No setting in this diagram estimates robustness to correlated sensor failures.

## Plan before these new cases

Freeze 512 fresh internal Switchyard layouts with four active keys under a distinct namespace. Use all five existing fits and all 13 arms. Hold each layout's idle stream, keys, initial signs, sensor faults and erasures, request times, mechanism and receipt order fixed. Do not fit or select another policy. Use the mixed sensor profile. The input pair are exactly the two keys visited again at output, possibly crossed. Vary only the following four bits, independently of which way the pair is routed.

- Bit 0 changes the first input key's correct sign after its receipt.
- Bit 1 changes the second input key's correct sign after its receipt.
- Bit 2 reverses the delivered receipt for the first input command.
- Bit 3 reverses the delivered receipt for the second input command.

Keep the other two objects at their sampled mixed drift and the final receipts truthful. All 16 patterns run for every layout. First commands must remain unchanged. A mask applied to a receipt refers to the original request identity, regardless of delivery order. Validate every trajectory in Python, C99 and WASM. Store the four decision bits, four correct bits, slot presence, mission outcome and trace digests. Check the unmodified first pair, feedback-invariant controls and the ECHO/INVERT complement.

## Reading the map

Let p be the independent probability of each of the two relevant sign changes and q the independent probability of each of the two receipt errors. For each mask with d changes and e errors, the weight is p to power d times (1−p) to power 2−d times q to power e times (1−q) to power 2−e. Average its binary outcomes over the paired layouts and five fixed fits. Sum all 16 weighted rates. This integrates all four binary perturbations exactly on the sampled layouts. It is still a finite estimate over sensor streams, layout draws and the fitted controllers.

Compare ECHO with its inference-time muted counterpart first. Show the first zero of their quadratic difference in q, if any, for fixed p. Also show RULE, CUE, TRUST and other controls. Use p = 21% and q = 0 as the initial mixed-channel reference. Show the endpoints, support arbitrary percentages and retain losses. The map is descriptive. No significance gates or changes to the main study follow from these cases.

The ordered SHA-256 of each seed followed by its draw fingerprint is `7c049a0b1b4884e3412d950e9cbf309ba34fab0dc4fac850516d7aa734b510b8`. All 512 fingerprints were distinct from each other and from the 5,632 main study layouts before scoring.
