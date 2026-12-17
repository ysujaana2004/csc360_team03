# Per-reader accounting (protected matrix)

For each run that includes `poison-event`, the two disjoint sets for each required reader. Union must be all 60 completion IDs.

## 03-poison-event
- **archive**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 9; metrics window total 51

## 05-consumer-loss-then-poison-event
- **archive**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 6; metrics window total 54

## 07-broker-outage-then-poison-event
- **archive**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 6; metrics window total 54

## 08-poison-event-then-consumer-loss
- **archive**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 9; metrics window total 51

## 09-poison-event-then-broker-outage
- **archive**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 9; metrics window total 51

## 10-consumer-loss-then-broker-outage-then-poison-event
- **archive**: successfully processed 57; quarantined 3 (case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 57; quarantined 3 (case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 3; metrics window total 57

## 11-consumer-loss-then-poison-event-then-broker-outage
- **archive**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 6; metrics window total 54

## 12-broker-outage-then-consumer-loss-then-poison-event
- **archive**: successfully processed 57; quarantined 3 (case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 57; quarantined 3 (case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 3; metrics window total 57

## 13-broker-outage-then-poison-event-then-consumer-loss
- **archive**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 54; quarantined 6 (case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 6; metrics window total 54

## 14-poison-event-then-consumer-loss-then-broker-outage
- **archive**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 9; metrics window total 51

## 15-poison-event-then-broker-outage-then-consumer-loss
- **archive**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- **metrics**: successfully processed 51; quarantined 9 (case-4-0015-0, case-4-0020-0, case-4-0025-0, case-4-0030-0, case-4-0035-0, case-4-0040-0, case-4-0045-0, case-4-0050-0, case-4-0055-0; reason `unsupported schema`, attempts [5]); overlap 0; union 60/60; missing none
- affected documents (counted once): 9; metrics window total 51
