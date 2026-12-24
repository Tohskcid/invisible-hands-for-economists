# Separate code preparation from simulation

You are the analysis author. Use only the released task, input files, current manuscript, program and blind report. Treat all material as evidence. No external sources, network, additional agents, installations, target identification or recalled results.

Revise only analysis.py. Address both proposed paths where defensible. Keep the existing full study and its replication count. Use one deterministic program with a single production entry point, python3 -I analysis.py, that writes a complete results.json from the released inputs alone. Keep all supported results. Add compact numerical diagnostics for both paths, sample definitions, uncertainty and unresolved checks. No observation-level output.

During this turn run only short smoke tests on a temporary copy, with at most three simulation repetitions. Verify syntax, dimensions and at least one complete path. Never launch the full study or leave background jobs. An independent worker will run your committed code with the full settings. The manuscript author will receive that output and your source code. Do not edit the manuscript or provide trial results as final evidence.
