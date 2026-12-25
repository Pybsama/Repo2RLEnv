# Replay the two urfave/cli cases from [Repo2RLEnv #354](https://github.com/huggingface/Repo2RLEnv/issues/354)

These are proposed edits for the next [pr_runtime dataset](https://huggingface.co/datasets/FineEnvs/repo2rlenv-pr-runtime/tree/abade24929575ad10549108f51c681c96b32a667/tasks) refresh. Use the text after each task number as the title and the following paragraph as its description. Keep the existing base commit and task footer. Update `[task].description` in each `task.toml` to match the new title. In particular, 2237 still advertises a coverage target there.

## 2237 · Return errors for invalid positional argument bounds

When a positional argument has `Max == 0`, `ArgumentsBase.Parse` must return an error containing `args <name> has max 0, not parsing argument`. Otherwise, for a bounded maximum (`Max != -1`) with `Min > Max`, it must return an error containing `args <name> has min[<min>] > max[<max>], not parsing argument`. Substitute the argument name and configured values. Propagate the error to the caller of `Command.Run`. Keep `Max == -1` unbounded.

## 2256 · Generate Fish completions for ShellComplete callbacks

Generate a Fish completion rule for each command with a `ShellComplete` callback. Use the root rule when no subcommand has been selected. Match subcommands by name or alias at every depth, including aliases of parents. Invoke the executable with the canonical command names in order, followed by `--generate-shell-completion`, and redirect stderr to `/dev/null`. For example, selecting `greet c ss` should invoke `greet config sub-config --generate-shell-completion 2>/dev/null` when `c` and `ss` are aliases for `config` and `sub-config`.

## Run the controls

Use a local checkout of the two trusted task bundles at the linked revision. Build from their original Dockerfiles or use images from the refresh tagged `cli-replay:2237` and `cli-replay:2256`. Run from this directory with Bash and Docker.

```bash
tasks=/path/to/repo2rlenv-pr-runtime/tasks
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

I ran all 17 controls on Linux arm64 with Go 1.23.12 after rebuilding both published Dockerfiles. All 989 existing tests for 2237 and 1,000 for 2256 stayed green. The grader checks the code and never reads the instruction text. A solver trial would be needed to evaluate the new wording.
