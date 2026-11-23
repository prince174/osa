#!/bin/sh
set -u
node --version
npm --version
npm pack lodash@4.17.20 --ignore-scripts --fetch-retries=0 \
  --registry=http://osa-denial-nginx.osa.svc.cluster.local/repository/osa-cross-npm/ \
  --cache=/tmp/npm-denial-cache \
  > /tmp/npm-denied.log 2>&1
status=$?
cat /tmp/npm-denied.log
printf '\nCLIENT_EXIT_CODE=%s\n' "$status"
test "$status" -ne 0
