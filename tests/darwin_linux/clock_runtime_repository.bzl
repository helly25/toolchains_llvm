"""Temporary CI experiment: use a locally built, pinned-source Kido runtime."""

def _impl(ctx):
    root = ctx.getenv("KIDO_EXPERIMENT_RUNTIME")
    if not root:
        fail("KIDO_EXPERIMENT_RUNTIME is required for this diagnostic branch")
    for binary in ["kido", "kido-runner"]:
        ctx.symlink(root + "/" + binary, binary)
    ctx.file("BUILD.bazel", 'exports_files(["kido", "kido-runner"])\n')

clock_runtime = repository_rule(
    implementation = _impl,
    environ = ["KIDO_EXPERIMENT_RUNTIME"],
    local = True,
)
