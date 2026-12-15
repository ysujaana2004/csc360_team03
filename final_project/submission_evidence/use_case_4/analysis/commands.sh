#!/bin/bash
# Runs every assessed and supporting experiment for use case 4 and records
# label -> evidence folder in analysis/manifest.tsv
cd $COURSE_REPO && . .venv-ai-lab/bin/activate
M=analysis/manifest.tsv; : > $M
L="python final_project/distributed_ai_lab.py"

# Shared settings
CASE="--use-case 4 --duration 80s --recover-at 25s"
VIEW="--event-use archive --event-use metrics --window-size 10s --window-advance 10s --time-basis event"
STREAM="--messaging-streaming STREAM --messaging-use events $VIEW"
BOUND="--outbox on --inbox on --dead-letter on --max-attempts 5 --allowed-lateness 40s"
FINAL="$STREAM $BOUND"
CHAIN="--mitigation deadline --mitigation queue --mitigation retry --mitigation attempt-timeout --deadline 45s --attempt-timeout 3s --queue-limit 60 --backoff exponential --jitter on"
CHAIN2="--mitigation deadline --mitigation retry --mitigation queue --mitigation attempt-timeout --deadline 45s --attempt-timeout 3s --queue-limit 60 --backoff exponential --jitter on"
PROBS="--problems consumer-loss broker-outage poison-event"

go() { # label, then args to run/matrix
  label=$1; shift
  out=$($L "$@" 2>&1)
  dir=$(echo "$out" | grep -o 'final_project/submission_evidence/use_case_4/[^ ]*' | head -1 | sed 's:/*$::')
  [ -z "$dir" ] && dir=$(echo "$out" | grep -oE 'submission_evidence/use_case_4/[A-Za-z0-9_.-]+' | head -1)
  printf '%s\t%s\t%s\n' "$label" "$dir" "$*" >> $M
  echo "$label -> $dir"
  [ -z "$dir" ] && echo "$out" | tail -5
}

# Baselines
go baseline_final run $CASE $FINAL $CHAIN
go baseline_naive run $CASE $STREAM

# Required matrices (same messaging design; only request protections differ)
go matrix_unprotected matrix $CASE $FINAL $PROBS
go matrix_protected matrix $CASE $FINAL $CHAIN $PROBS
# Extra matrix: plain stream without outbox/inbox/DLQ/lateness, no protections
go matrix_naive matrix $CASE $STREAM $PROBS

# Changed protection order: one pair, two triples, plus surge for both orders
go order2_pair_CL_BO run $CASE $FINAL $CHAIN2 --fault consumer-loss@5s --fault broker-outage@10s
go order2_triple_CL_BO_PE run $CASE $FINAL $CHAIN2 --fault consumer-loss@5s --fault broker-outage@10s --fault poison-event@15s
go order2_triple_PE_BO_CL run $CASE $FINAL $CHAIN2 --fault poison-event@5s --fault broker-outage@10s --fault consumer-loss@15s
go order1_surge run $CASE $FINAL $CHAIN --fault surge@5s
go order2_surge run $CASE $FINAL $CHAIN2 --fault surge@5s

# Surge without protections, and with too much admission capacity
go surge_unprotected run $CASE $FINAL --fault surge@5s
go surge_workers8 run $CASE $FINAL $CHAIN --workers 8 --fault surge@5s

# Messaging transport comparisons
go direct_baseline run $CASE --messaging-streaming DIRECT $VIEW --dead-letter on --max-attempts 5 --allowed-lateness 40s
go direct_consumer_loss run $CASE --messaging-streaming DIRECT $VIEW --dead-letter on --max-attempts 5 --allowed-lateness 40s --fault consumer-loss@5s
go direct_poison run $CASE --messaging-streaming DIRECT $VIEW --dead-letter on --max-attempts 5 --allowed-lateness 40s --fault poison-event@5s
go queue_archive_only run $CASE --messaging-streaming QUEUE --messaging-use events --event-use archive $BOUND
go stream_events_broker_outage run $CASE $FINAL $CHAIN --fault broker-outage@5s
go stream_both_broker_outage run $CASE --messaging-streaming STREAM --messaging-use both $VIEW $BOUND $CHAIN --fault broker-outage@5s
go stream_both_baseline run $CASE --messaging-streaming STREAM --messaging-use both $VIEW $BOUND $CHAIN

# Recovery / streaming investigations
go state_none_consumer_loss run $CASE $FINAL $CHAIN --state-recovery none --fault consumer-loss@5s
go state_external_consumer_loss run $CASE $FINAL $CHAIN --state-recovery none --state-location external --fault consumer-loss@5s
go lateness5_consumer_loss run $CASE $STREAM --outbox on --inbox on --dead-letter on --max-attempts 5 $CHAIN --fault consumer-loss@5s
go latedrop_consumer_loss run $CASE $FINAL $CHAIN --late-policy drop --fault consumer-loss@5s
go acks0_broker_outage run $CASE $FINAL $CHAIN --producer-acks 0 --fault broker-outage@5s
go no_outbox_broker_outage run $CASE $STREAM --inbox on --dead-letter on --max-attempts 5 --allowed-lateness 40s $CHAIN --fault broker-outage@5s
go no_dlq_poison run $CASE $STREAM --outbox on --inbox on --max-attempts 5 --allowed-lateness 40s $CHAIN --fault poison-event@5s
go dup_inbox_on run $CASE $FINAL $CHAIN --fault duplicate-events@5s
go dup_inbox_off run $CASE $STREAM --outbox on --dead-letter on --max-attempts 5 --allowed-lateness 40s $CHAIN --fault duplicate-events@5s
go late_events run $CASE $FINAL $CHAIN --fault late-events@5s

# Storage and coordination comparisons (storage-loss is exploratory for this case)
go storage_default_loss run $CASE $FINAL $CHAIN --fault storage-loss@5s
go storage_ackall_loss run $CASE $FINAL $CHAIN --write-completion ACK_ALL --fault storage-loss@5s
go storage_ackone_loss run $CASE $FINAL $CHAIN --write-completion ACK_ONE --fault storage-loss@5s
go storage_repl_state run $CASE $FINAL $CHAIN --replication STATE
go storage_slots_loss run $CASE $FINAL $CHAIN --partitioning SLOTS --fault storage-loss@5s
go storage_raft_loss run $CASE $FINAL $CHAIN --leader-election RAFT_STYLE --fault storage-loss@5s
go storage_exactly_once run $CASE $FINAL $CHAIN --processing-guarantees EXACTLY_ONCE --fault consumer-loss@5s
go storage_forward_loss run $CASE $FINAL $CHAIN --request-routing FORWARD --fault storage-loss@5s
go storage_single_leader_loss run $CASE $FINAL $CHAIN --leader-replication SINGLE_LEADER --fault storage-loss@5s
go storage_ryw_loss run $CASE $FINAL $CHAIN --session-models READ_OWN_WRITES --fault storage-loss@5s
