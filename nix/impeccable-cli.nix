{ pkgs }:

# impeccable — UI anti-pattern / design-quality CLI backing the impeccable:*
# skills. Built from the published npm tarball (the GitHub repo only ships a
# bun.lock, which buildNpmPackage can't consume), with a runtime-only
# package-lock.json vendored at ./impeccable-cli/package-lock.json.
#
# The published manifest leaks the whole upstream monorepo's devDependencies
# (astro, wrangler, playwright, AI SDKs — ~700 lock entries) plus an
# optionalDependency on puppeteer that nothing under cli/ imports. Both are
# stripped from package.json in postPatch — the vendored lock was generated
# from the stripped manifest, and `npm ci` requires the two to agree.
#
# Refresh recipe (when bumping `version`):
#   1. Update the `src` hash (registry integrity is already SRI):
#        curl -s https://registry.npmjs.org/impeccable/<version> | jq -r .dist.integrity
#   2. Regenerate the vendored lock from the stripped manifest:
#        curl -sO https://registry.npmjs.org/impeccable/-/impeccable-<version>.tgz
#        tar xzf impeccable-<version>.tgz && cd package
#        jq 'del(.devDependencies, .optionalDependencies)' package.json > p && mv p package.json
#        npm install --package-lock-only --ignore-scripts
#        cp package-lock.json <repo>/nix/impeccable-cli/package-lock.json
#   3. Recompute the deps hash:
#        nix run nixpkgs#prefetch-npm-deps -- nix/impeccable-cli/package-lock.json

pkgs.buildNpmPackage rec {
  pname = "impeccable";
  version = "2.3.2";

  src = pkgs.fetchurl {
    url = "https://registry.npmjs.org/impeccable/-/impeccable-${version}.tgz";
    hash = "sha512-tfZzf1dzCT9HWSaNvw1TckZNhilnQYgB+J7Vqf6dsiWApXGDYWje3yI0IknuY0Pp8QJHxNkowQ9zCS5jg9O93g==";
  };

  postPatch = ''
    ${pkgs.jq}/bin/jq 'del(.devDependencies, .optionalDependencies)' package.json > package.json.stripped
    mv package.json.stripped package.json
    cp ${./impeccable-cli/package-lock.json} package-lock.json
  '';

  npmDepsHash = "sha256-e20nkS3WMI+0T60CYbAjx5wJZGW+4INEJOJhJPXG9aY=";

  dontNpmBuild = true;

  # npmInstallHook runs `npm pack`, which would trigger upstream's
  # prepack/postpack README-swapping scripts; they assume a git checkout
  # layout and fail against the published tarball.
  npmPackFlags = [ "--ignore-scripts" ];

  meta = with pkgs.lib; {
    description = "Detect UI anti-patterns and design quality issues from the command line";
    homepage = "https://github.com/pbakaus/impeccable";
    license = licenses.asl20; # package.json says "SEE LICENSE FILE"; LICENSE is stock Apache-2.0
    mainProgram = "impeccable";
  };
}
