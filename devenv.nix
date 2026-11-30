{
  pkgs,
  lib,
  config,
  ...
}:

let
  # Postgres for the second database adapter: every integration test runs on
  # SQLite and on Postgres (ADR 0003). Unix socket only, no TCP port to clash
  # with other projects' databases.
  pgDatabase = "bbq_me_test";

  # Design-quality CLI behind the vendored impeccable skill (.claude/skills/impeccable).
  impeccableCli = import ./nix/impeccable-cli.nix { inherit pkgs; };
in
{
  dotenv.disableHint = true;

  # https://devenv.sh/packages/
  packages = with pkgs; [
    git
    jq
    tailwindcss_4 # daisyUI build (scripts.build-css); the built CSS is committed so uvx users need no Node
    playwright-driver.browsers # Chromium for the Playwright E2E tests
    nodejs # runs the impeccable skill's scripts (node .claude/skills/impeccable/scripts/*.mjs)
    impeccableCli # `impeccable detect`: UI anti-pattern scan for the impeccable skill
    # The workflow linters `check` runs; CI's job "workflow linters" installs the same versions.
    zizmor
    actionlint
  ];

  languages.python = {
    enable = true;
    package = pkgs.python314; # matches .python-version 3.14 and requires-python >=3.14
    uv = {
      enable = true;
      sync = {
        enable = true;
        allGroups = true;
      };
    };
  };

  env = {
    PLAYWRIGHT_BROWSERS_PATH = "${pkgs.playwright-driver.browsers}";
    PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS = "true";
    # Read by tests/conftest.py: integration tests run against this Postgres too.
    # services.postgres puts its socket in PGHOST (a short /tmp path: socket paths are length-limited).
    BBQ_ME_TEST_POSTGRES_DSN = "postgresql:///${pgDatabase}?host=${config.env.PGHOST}";
  };

  # https://devenv.sh/services/
  services.postgres = {
    enable = true;
    package = pkgs.postgresql_17;
    listen_addresses = ""; # socket only
    initialDatabases = [ { name = pgDatabase; } ];
  };

  # https://devenv.sh/processes/
  # Dogfooding: `devenv up` runs bbq-me for this repository, the same way
  # other projects run it through the flake's devenv module.
  processes.bbq-me.exec = "uv run bbq-me serve --no-browser";

  # https://devenv.sh/scripts/
  # Vendored front-end assets: fetch the exact versions in vendor.toml and
  # verify their SHA-256 (ADR 0001). `vendor-sync --check` only verifies.
  scripts.vendor-sync.exec = ''uv run python "$DEVENV_ROOT/tools/vendor_sync.py" "$@"'';

  # Tailwind v4 + daisyUI -> src/bbq_me/platform/static/app.css (committed).
  scripts.build-css.exec = ''
    tailwindcss --cwd "$DEVENV_ROOT" \
      --input "$DEVENV_ROOT/src/bbq_me/platform/styles/app.css" \
      --output "$DEVENV_ROOT/src/bbq_me/platform/static/app.css" \
      --minify "$@"
  '';

  # gettext catalogs (en, de): extract -> update .po -> compile .mo (committed).
  scripts.i18n.exec = ''uv run python "$DEVENV_ROOT/tools/i18n.py" "$@"'';

  # The next version in every place that names it, then the lock file (docs/RELEASING.md).
  # Merging develop into main with that version is the release (ADR 0015).
  scripts.bump-version.exec = ''
    set -euo pipefail
    cd "$DEVENV_ROOT"
    uv run python tools/bump_version.py "$@"
    uv lock
  '';

  # Everything CI runs, in the same order.
  scripts.check.exec = ''
    set -euo pipefail
    cd "$DEVENV_ROOT"
    uv run ruff format --check .
    uv run ruff check .
    uv run lint-imports
    vendor-sync --check
    i18n check
    # The workflows: zizmor (security; offline here, CI also asks GitHub about the pinned
    # actions) and actionlint (syntax, expressions; without shellcheck and pyflakes, whose
    # versions would be the machine's).
    zizmor --offline --pedantic --no-progress .github/
    actionlint -shellcheck= -pyflakes=
    # The committed CSS is what the sources give (it is built from the templates and app.js).
    css="$(mktemp)"
    tailwindcss --cwd "$DEVENV_ROOT" \
      --input "$DEVENV_ROOT/src/bbq_me/platform/styles/app.css" --output "$css" --minify 2>/dev/null
    if ! cmp -s "$css" src/bbq_me/platform/static/app.css; then
      rm -f "$css"
      echo "src/bbq_me/platform/static/app.css is not what build-css gives: run build-css and commit the file" >&2
      exit 1
    fi
    rm -f "$css"
    # initialDatabases only runs on a fresh initdb; make sure the test database exists.
    if [ -S "$PGHOST/.s.PGSQL.5432" ]; then
      createdb --host "$PGHOST" ${pgDatabase} 2>/dev/null || true
    fi
    uv run pytest "$@"
  '';

  # https://devenv.sh/git-hooks/
  # Vendored and generated files stay byte-identical (hash-locked / compiled).
  git-hooks.excludes = [
    "^src/bbq_me/platform/static/vendor/"
    "^src/bbq_me/platform/static/app\\.css$"
    "^tools/tailwind/"
    "^\\.claude/skills/impeccable/"
    "^nix/impeccable-cli/"
    "^src/bbq_me/locales/"
    "^vendor\\.lock\\.toml$"
    "^(devenv|flake|uv)\\.lock$"
  ];
  git-hooks.hooks = {
    ruff = {
      enable = true;
      entry = lib.mkForce "uv run ruff check --fix --exit-non-zero-on-fix";
    };
    ruff-format = {
      enable = true;
      entry = lib.mkForce "uv run ruff format";
    };
    import-linter = {
      enable = true;
      name = "import-linter";
      entry = "uv run lint-imports";
      pass_filenames = false;
      files = "\\.py$";
    };
    trim-trailing-whitespace.enable = true;
    end-of-file-fixer.enable = true;
    check-toml.enable = true;
    check-merge-conflicts.enable = true;
    detect-private-keys.enable = true;
    nixfmt.enable = true;
  };

  # https://devenv.sh/basics/
  enterShell = ''
    echo "bbq-me development shell"
    echo ""
    echo "  Run:      devenv up            (postgres + bbq-me for this repo)"
    echo "            uv run bbq-me --help"
    echo "  Check:    check                (format, lint, import contracts, vendor, i18n, tests)"
    echo "  Assets:   vendor-sync [--check], build-css"
    echo "  i18n:     i18n extract|update|compile|check"
  '';

  # https://devenv.sh/tests/
  enterTest = ''
    check
  '';
}
