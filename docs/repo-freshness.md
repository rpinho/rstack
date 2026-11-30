# Repo freshness: every clone and backup on every host

On 11-13 an audit found 8 stale public repos, 7 stale or missing retros, and live code that differed from the repo it came from. Nothing had failed; each had aged. Three tools turn that audit into code, highest layer first.

**Numbers are rendered, not typed.** `rstack/tools/readme-blocks` fills marked blocks in a README, `<!-- auto:NAME -->...<!-- /auto -->`, from their source: a GitHub pull request count, a count or the latest value in a JSONL ledger such as `lanes/<lane>/RESULTS.jsonl`, or a command's output. The mapping is `readme-blocks.json` next to the README. `readme-blocks render README.md` rewrites the blocks; `readme-blocks check README.md` exits 1 and names each stale block. A source it cannot read is an error (exit 2), never a pass. For a published repo the blocks live in the private source, and the publish carries them out.

**A public result is not logged until the README shows it.** A lane that publishes declares `lanes/<lane>/PUBLIC.json`:

```json
{"repo": "~/dev/demo", "readme": "README.md", "config": "readme-blocks.json"}
```

`log-result --new yes` then renders the README's blocks against the ledger plus the new row and refuses unless the README committed at the repo's HEAD already equals that render. The refusal prints the render command and the `--utc` to log the row again with. A lane with no public repo passes `--private`, and the row records `private: true`.

**The nightly check is gone (11-30 cull).** `repo-freshness` was deleted: it listed drift nobody read. Run `git status` and the readme-blocks render yourself; the one outcome number is `harness/tools/published/published.py`.
