# pytest on SAT

- Use `--capture=sys` when `os.dup` is unavailable. With SDK 34, FD capture can start if you create an empty `"$scratch/dev/null"` and pass `-- --read "$scratch/dev::/dev" --write "$scratch::/tmp"`.
- Pass `--log-file=/tmp/pytest.log` with a writable `/tmp` mount. Use `-p no:debugging` if `pdb` is missing.
- Run subprocess and PTY tests on host Python. See [test results](testresults.md).
