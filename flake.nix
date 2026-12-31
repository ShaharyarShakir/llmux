{
  description = "llmux: OpenAI-compatible gateway for language models";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell {
          packages = [
            pkgs.python315
            pkgs.uv
            pkgs.nodejs
            pkgs.pnpm
            pkgs.ollama
          ];

          shellHook = ''
            # Use the Python from Nix, never one uv downloads itself
            export UV_PYTHON=${pkgs.python315}/bin/python3
            export UV_PYTHON_DOWNLOADS=never
            ${pkgs.lib.optionalString pkgs.stdenv.hostPlatform.isLinux ''
              # Prebuilt Python wheels expect the C++ runtime
              export LD_LIBRARY_PATH=${pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib pkgs.zlib ]}''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
            ''}
            [ -d backend/.venv ]     || echo "llmux: run 'cd backend && uv sync' to install Python packages"
            [ -d web/node_modules ]  || echo "llmux: run 'cd web && pnpm install' to install web packages"
          '';
        };
      });
    };
}
