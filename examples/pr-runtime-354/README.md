# Stage and check the two urfave/cli tasks from [Repo2RLEnv #354](https://github.com/huggingface/Repo2RLEnv/issues/354)

The drafts for [2237](2237.md) and [2256](2256.md) specify the two argument errors and Fish callback behavior. Each draft supplies both the instruction title and the task description.

## Prepare a local pair

Start with [dataset revision abade249](https://huggingface.co/datasets/FineEnvs/repo2rlenv-pr-runtime/tree/abade24929575ad10549108f51c681c96b32a667). You need `manifest.json` and the two complete task directories, `tasks/urfave__cli-2237` and `tasks/urfave__cli-2256`. Run from this directory with Python 3.12 or later. Pick a new destination outside the checkout.

```bash
python3 prepare.py /path/to/repo2rlenv-pr-runtime /tmp/cli-candidates
diff -u expected.json /tmp/cli-candidates/checksums.json
```

[prepare.py](prepare.py) writes two candidate bundles under `tasks/` in the destination. Only `instruction.md` and `task.toml` change. It retains the base-commit footer and computes `metadata.repo2env.content_hash` from the exact instruction bytes, one NUL byte and the reference patch bytes, following the [single-step emitter](https://github.com/huggingface/Repo2RLEnv/blob/1e6a6d14dc8d224fc5446a68c3e2cbf3356bb890/src/repo2rlenv/emitter/harbor.py#L101-L111).

The separate [checksum report](expected.json) includes each new content hash and the six artifact hashes. In both published bundles the Dockerfile and verifier hashes differ from the [manifest](https://huggingface.co/datasets/FineEnvs/repo2rlenv-pr-runtime/blob/abade24929575ad10549108f51c681c96b32a667/manifest.json) before any edits. The script checks each Dockerfile against its task's `inline_recipe_sha256` and the shared verifier against its digest at `abade249`. The other four hashes must match the manifest. The source manifest and registry stay in the original checkout. The retained `pr_runtime.validation_status` describes the original test split. Record fresh validation results when the replacement bundles have been graded.

## Run the controls on the replacements

Once the replacement bundles are ready, point `tasks` at their parent directory. Build the new images from those bundles on a trusted Docker host with Bash.


```bash
tasks=/path/to/replacement/tasks
for n in 2237 2256
do
    docker build -t "cli-replay:$n" "$tasks/urfave__cli-$n/environment"
done
bash replay.sh "$tasks"
```

Each row in [replay.sh](replay.sh) specifies a task, control and expected reward. The script starts a fresh container with networking disabled for each row. It mounts the tests and reference patch read-only. [case.py](case.py) checks the base revision and patch digest, applies the selected changes in the container, runs the published grader and checks its JSON report. Output columns give the task, control, reward, newly passing tests and preserved tests.

| Task | Control | Expected reward |
| --- | --- | --- |
| Both | No changes / full reference patch | 0 / 1 |
| 2237 | Changes outside `args.go` only | 0 |
| 2237 | Either invalid bound alone | 0.5 each, with different tests passing |
| 2237 | Both bounds alone, with or without a message prefix | 1 |
| 2237 | Both errors with the required substrings reworded | 0 |
| 2256 | Root only, subcommands only, or stopping at the first level | 0 each |
| 2256 | Omit all aliases, just a parent alias set, or just a nested child alias set | 0 each |
| 2256 | Match aliases but invoke the callback using aliases | 0 |

The earlier run of all 17 controls used the original published Dockerfiles on Linux arm64 with Go 1.23.12. All 989 existing tests for 2237 and 1,000 for 2256 stayed green. The grader checks the code and never reads the instruction text. A solver trial would be needed to evaluate the new wording.
