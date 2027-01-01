#!/bin/sh
# The default launcher requires an isolated agent sidecar. Single-container deployments
# explicitly select uid zero to prepare their temporary mounts and drop privileges below.
set -eu
if [ "$(id -u)" = 10001 ]; then
    exec /usr/bin/tini -- /opt/octryx/venv/bin/python -I /opt/split/runner.py launcher
fi
if [ "$(id -u)" != 0 ]; then
    echo "Unsupported runner identity" >&2
    exit 1
fi
# A Kubernetes emptyDir comes without the sticky bit: no account may move another's folder out of /tmp.
chmod 1777 /tmp
install -d -o octryx -g agent -m 3770 /var/lib/octryx
install -d -o octryx -g agent -m 2770 /workspace
install -d -o agent -g agent -m 0700 /tmp/agent-home
install -d -o octryx -g octryx -m 0700 /tmp/home
export OCTRYX_AGENT_UID=10002 OCTRYX_SHARED_STATE=1
umask 007
exec setpriv --no-new-privs --reuid=octryx --regid=octryx --init-groups \
  --inh-caps=-all,+setuid,+setgid --ambient-caps=-all,+setuid,+setgid \
  /usr/bin/tini -- python -I -c 'import sys; sys.path.insert(0, "/opt/octryx/lib"); from octryx_claude.entry import main; sys.exit(main())' \
  device run --runner
