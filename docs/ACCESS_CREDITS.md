# Credits profile access check

Checked on 2026-11-06 with `scripts/check_models.py --all`.
Four minimal requests, output cap 512, no evaluation tasks sent.
Values below are the captured checker output. Costs use configured uncached rates.

```text
== vertex-gemini-3-8-flash-medium (vertex_gemini) ==
  configured id: gemini-3.8-flash
  echoed id:     gemini-3.8-flash
  effort accepted: yes (effort=medium)
  stop reason: STOP
  input tokens 7, output tokens 83, reasoning tokens 82
  cost of this check USD 0.000316
== vertex-gemini-4-argon-medium (vertex_gemini) ==
  configured id: gemini-4-argon
  echoed id:     gemini-4-argon
  effort accepted: yes (effort=medium)
  stop reason: STOP
  input tokens 38, output tokens 5, reasoning tokens None
  cost of this check USD 0.000126
== meta-muse-muse-spark-1-3-medium (meta_muse) ==
  configured id: muse-spark-1.3
  echoed id:     muse-spark-1.3
  effort accepted: yes (effort=medium)
  stop reason: completed
  input tokens 15, output tokens 270, reasoning tokens 260
  cost of this check USD 0.001166
== meta-muse-muse-wonder-1-0-medium (meta_muse) ==
  configured id: muse-wonder-1.0
  echoed id:     muse-wonder-1.0
  effort accepted: yes (effort=medium)
  stop reason: completed
  input tokens 15, output tokens 60, reasoning tokens 50
  cost of this check USD 0.001260
checked 4 model(s), 0 failed
```

## Configured Muse output ceiling

Both Muse entries also accepted the configured 65,536-token ceiling on a
minimal request. This checks request acceptance, not generation at that length.

```text
== meta-muse-muse-spark-1-3-medium (meta_muse) ==
  configured id: muse-spark-1.3
  echoed id:     muse-spark-1.3
  effort accepted: yes (effort=medium)
  stop reason: completed
  input tokens 15, output tokens 260, reasoning tokens 250
  cost of this check USD 0.001124
== meta-muse-muse-wonder-1-0-medium (meta_muse) ==
  configured id: muse-wonder-1.0
  echoed id:     muse-wonder-1.0
  effort accepted: yes (effort=medium)
  stop reason: completed
  input tokens 15, output tokens 83, reasoning tokens 73
  cost of this check USD 0.001720
checked 2 model(s), 0 failed
```
