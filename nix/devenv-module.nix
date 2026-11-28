# devenv module: run bbq-me as a process of another project (`devenv up`)
# and put the `bbq-me` CLI on its PATH for the agent.
{ self }:
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.services.bbq-me;
in
{
  options.services.bbq-me = {
    enable = lib.mkEnableOption "the bbq-me planning UI for this project";

    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
      defaultText = lib.literalExpression "bbq-me from its flake";
      description = "The bbq-me package.";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 8765;
      description = "Preferred port; bbq-me takes any free port when it is in use.";
    };

    adrDir = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      example = "design";
      description = "Where ADRs from the grilling go (relative to the project root). Default: pyproject/.bbq-me.toml, else docs/adr.";
    };

    openBrowser = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Open the UI in the browser when the process starts.";
    };

    databaseUrl = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      example = "postgresql:///bbq_me";
      description = "Database URL; default is a SQLite file in .bbq-me/.";
    };
  };

  config = lib.mkIf cfg.enable {
    packages = [ cfg.package ];

    processes.bbq-me.exec = lib.concatStringsSep " " (
      [
        (lib.getExe' cfg.package "bbq-me")
        "serve"
        "--port"
        (toString cfg.port)
      ]
      ++ lib.optional (!cfg.openBrowser) "--no-browser"
      ++ lib.optionals (cfg.adrDir != null) [
        "--adr-dir"
        (lib.escapeShellArg cfg.adrDir)
      ]
      ++ lib.optionals (cfg.databaseUrl != null) [
        "--database-url"
        (lib.escapeShellArg cfg.databaseUrl)
      ]
    );
  };
}
