{ lib, self }:
let
  states = [ "on" "off" "ejected" ];
  gates = [ "principles" "decisions" "contracts" "acceptance" "architecture" "model" "build" ];
  approvers = [ "person" "agent" ];
  registry = builtins.fromTOML (builtins.readFile ../skills/manifest.toml);
  skillDirs = builtins.attrNames (lib.filterAttrs (_: kind: kind == "directory") (builtins.readDir ../skills));

  defaultOf = name: (registry.skills.${name} or { }).default or "on";
  requiresOf = name: (registry.skills.${name} or { }).requires or [ ];
  citedBy = name: (registry.skills.${name} or { }).citedByRules or false;
  retired = registry.retired or { };
  retiredNames = builtins.attrNames retired;

  checked =
    assert lib.assertMsg (builtins.all (name: builtins.elem name skillDirs) (builtins.attrNames (registry.skills or { })))
      "skills/manifest.toml lists a skill that has no folder in skills/";
    assert lib.assertMsg
      (builtins.all (name: builtins.all (needed: builtins.elem needed skillDirs) (requiresOf name)) skillDirs)
      "skills/manifest.toml requires a skill that has no folder in skills/";
    assert lib.assertMsg (builtins.all (name: builtins.elem (defaultOf name) states) skillDirs)
      "skills/manifest.toml gives a skill a default other than on, off, or ejected";
    assert lib.assertMsg (builtins.all (name: !(builtins.elem name skillDirs)) retiredNames)
      "skills/manifest.toml retires a skill that still has a folder in skills/";
    true;

  # Reads a project's manifest and returns what each skill and the rules are set to.
  # Throws on a state or skill it does not know, or on a missing required skill.
  resolve = manifestPath:
    assert checked;
    let
      manifest = if builtins.pathExists manifestPath then builtins.fromTOML (builtins.readFile manifestPath) else { };
      chosen = manifest.skills or { };
      unknown = builtins.filter (name: !(builtins.elem name skillDirs) && !(builtins.elem name retiredNames)) (builtins.attrNames chosen);
      retiredChosen = builtins.filter (name: builtins.elem name retiredNames) (builtins.attrNames chosen);
      retiredEjected = builtins.filter (name: chosen.${name} == "ejected") retiredChosen;
      stateOf = name: chosen.${name} or (defaultOf name);
      badState = builtins.filter (name: !(builtins.elem (stateOf name) states)) skillDirs;
      inState = wanted: builtins.filter (name: stateOf name == wanted) skillDirs;
      present = name: stateOf name != "off";
      rules = (manifest.rules or { }).regenerative or "on";
      repositoryContext = (manifest.rules or { }).repository_context or "on";
      mutationCadence = (manifest.rules or { }).mutation_cadence or "nightly";
      seedSkip = (manifest.seeds or { }).skip or [ ];
      paths = manifest.paths or { };
      badPathKeys = builtins.filter (key: key != "principles") (builtins.attrNames paths);
      principlesPath = paths.principles or "docs/principles";
      principlesParts = builtins.filter (part: part != "" && part != ".") (lib.splitString "/" principlesPath);
      reference = [ "docs" "reference" ];
      principlesOk =
        builtins.isString principlesPath
        && principlesParts != [ ]
        && !(lib.hasPrefix "/" principlesPath)
        && !(builtins.elem ".." principlesParts)
        && lib.take (builtins.length principlesParts) reference != principlesParts
        && lib.take 2 principlesParts != reference;
      approvals = manifest.approvals or { };
      notGates = [ "independence" "escalations" "tightening" ];
      tighteningList = approvals.tightening or [ "agent" "person" ];
      badGates = builtins.filter (gate: !(builtins.elem gate notGates) && !(builtins.elem gate gates)) (builtins.attrNames approvals);
      badApprovers = builtins.filter
        (gate: let who = approvals.${gate}; in !(builtins.isList who && who != [ ] && builtins.all (each: builtins.elem each approvers) who))
        (builtins.filter (gate: !(builtins.elem gate notGates)) (builtins.attrNames approvals));
      independence = approvals.independence or "session";
      escalations = approvals.escalations or [ ];

      missing = lib.concatMap
        (name: map (needed: { inherit name needed; }) (builtins.filter (needed: !(present needed)) (requiresOf name)))
        (builtins.filter present skillDirs);
      mentionRules = builtins.filter (name: stateOf name == "off" && citedBy name) skillDirs;

      warnRetired = lib.foldl' (value: name:
        lib.warn "Skill ${name} is retired from Threnos. ${retired.${name}.note or ""} Remove its line from .threnos/config.toml." value);
      warn = value: names: warnRetired (lib.foldl' (value: name: lib.warn "Skill ${name} is off, and the shared rules tell agents to use it." value) value names) retiredChosen;
    in
    assert lib.assertMsg (unknown == [ ]) "The manifest names skills that do not exist: ${toString unknown}";
    assert lib.assertMsg (badState == [ ]) "Each skill must be on, off, or ejected. Fix: ${toString badState}";
    assert lib.assertMsg (builtins.elem rules [ "on" "ejected" ]) "rules.regenerative must be on or ejected";
    assert lib.assertMsg (builtins.elem repositoryContext [ "on" "off" ]) "rules.repository_context must be on or off";
    assert lib.assertMsg (builtins.elem mutationCadence [ "nightly" "local" ]) "rules.mutation_cadence must be nightly or local";
    assert lib.assertMsg (badGates == [ ]) "approvals names gates that do not exist: ${toString badGates}. Gates: ${toString gates}";
    assert lib.assertMsg (badApprovers == [ ]) "approvals.${toString badApprovers} must be a non-empty list of person or agent";
    assert lib.assertMsg (builtins.elem independence [ "session" "harness" ]) "approvals.independence must be session or harness";
    assert lib.assertMsg (builtins.isList tighteningList && tighteningList != [ ] && builtins.all (each: builtins.elem each approvers) tighteningList)
      "approvals.tightening must be a non-empty list of person or agent";
    assert lib.assertMsg
      (builtins.isList escalations && builtins.all (each: builtins.isString each && builtins.match "[[:space:]]*" each == null) escalations)
      "approvals.escalations must be a list of non-empty strings";
    assert lib.assertMsg (builtins.isList seedSkip && builtins.all builtins.isString seedSkip) "seeds.skip must be a list of paths";
    assert lib.assertMsg (badPathKeys == [ ]) "paths names settings that do not exist: ${toString badPathKeys}. Settings: principles";
    assert lib.assertMsg principlesOk
      "paths.principles must be a folder relative to the project root, with no .. part, and not docs/reference, inside it, or a folder that contains it";
    assert lib.assertMsg (missing == [ ])
      (lib.concatMapStringsSep "; " (each: "${each.name} requires ${each.needed}, which is off") missing);
    warn
      {
        on = inState "on";
        off = inState "off";
        ejected = inState "ejected" ++ retiredEjected;
        inherit rules repositoryContext mutationCadence seedSkip approvals;
      }
      (if rules == "on" then mentionRules else [ ]);

  ownedEntries = resolved:
    lib.optional (resolved.rules == "on") ".agents/rules/regenerative.md"
    ++ lib.concatMap (name: [ ".agents/skills/${name}" ".claude/skills/${name}" ]) resolved.on;

  ejectedEntries = resolved:
    lib.optional (resolved.rules == "ejected") ".agents/rules/regenerative.md"
    ++ lib.concatMap (name: [ ".agents/skills/${name}" ".claude/skills/${name}" ]) resolved.ejected;

  # Starting files that sync writes once, only when the project has nothing at that path. They belong to the project.
  # Each is { dest, src }.
  folderOf = folder: builtins.map (name: { dest = null; src = folder + "/${name}"; inherit name; })
    (builtins.attrNames (lib.filterAttrs (_: kind: kind == "regular") (builtins.readDir folder)));
  allSeedFiles =
    [
      { dest = "AGENTS.md"; src = ../templates/AGENTS.md; }
      { dest = "CLAUDE.md"; src = ../templates/CLAUDE.md; }
      { dest = "docs/reference/decision-record-front-matter.md"; src = ../templates/decision-record-front-matter.md; }
      { dest = "docs/stack/repowise.md"; src = ../templates/repowise.md; }
      { dest = "docs/stack/osv-scanner.md"; src = ../templates/osv-scanner.md; }
      { dest = "docs/reference/acceptance-scenarios.md"; src = ../templates/acceptance/README.md; }
      { dest = "acceptance/scenarios/example-command.yaml.example"; src = ../templates/acceptance/example-command.yaml.example; }
      { dest = "acceptance/scenarios/example-protocol.yaml.example"; src = ../templates/acceptance/example-protocol.yaml.example; }
      # Skeletons a project copies once per record, component, or stack topic.
      { dest = "docs/reference/templates/adr.md"; src = ../templates/decisions/adr.md; }
      { dest = "docs/reference/templates/product-principles.md"; src = ../templates/product-principles.md; }
      { dest = "docs/decisions/README.md"; src = ../templates/decisions/README.md; }
      { dest = "docs/reference/templates/contract/contract.md"; src = ../templates/contract/contract.md; }
      { dest = "docs/reference/templates/contract/cases.json"; src = ../templates/contract/cases.json; }
      { dest = "docs/reference/templates/stack-topic.md"; src = ../templates/stack-topic.md; }
      { dest = "docs/reference/templates/issue-sizing.md"; src = ../templates/issue-sizing.md; }
      { dest = "docs/reference/templates/accepted-survivors.txt"; src = ../templates/accepted-survivors.txt; }
    ]
    ++ map (each: { dest = ".github/workflows/${each.name}"; inherit (each) src; }) (folderOf ../templates/workflows)
    ++ map (each: { dest = ".github/ISSUE_TEMPLATE/${each.name}"; inherit (each) src; }) (folderOf ../templates/issues);

  # The Repowise guide is left out when the project turned repository context off.
  seedFilesFor = resolved: builtins.filter (each: !(resolved.repositoryContext == "off" && each.dest == "docs/stack/repowise.md")) allSeedFiles;

  lines = list: lib.concatStringsSep "\n" list + "\n";

  mkTree = pkgs: resolved:
    pkgs.runCommand "threnos-tree" { } ''
      mkdir -p $out/.agents/skills $out/.agents/rules $out/.claude/skills $out/seed
      ${lib.optionalString (resolved.rules == "on") (
        if resolved.repositoryContext == "on"
        then "sed -e '/^<!-- repository-context:start -->$/d' -e '/^<!-- repository-context:end -->$/d' ${../rules/regenerative.md} | cat -s > $out/.agents/rules/regenerative.md"
        else "sed '/^<!-- repository-context:start -->$/,/^<!-- repository-context:end -->$/d' ${../rules/regenerative.md} | cat -s > $out/.agents/rules/regenerative.md"
      )}
      ${lib.concatMapStrings (name: ''
        cp -r ${../skills + "/${name}"} $out/.agents/skills/${name}
        ln -s ../../.agents/skills/${name} $out/.claude/skills/${name}
      '') resolved.on}
      ${lib.concatMapStrings (each: ''
        mkdir -p $out/seed/${builtins.dirOf each.dest}
        cp ${each.src} $out/seed/${each.dest}
      '') (seedFilesFor resolved)}
      cp ${pkgs.writeText "seedskip" (lines resolved.seedSkip)} $out/seedskip.txt
      cp ${pkgs.writeText "owned" (lines (ownedEntries resolved))} $out/owned.txt
      cp ${pkgs.writeText "ejected" (lines (ejectedEntries resolved))} $out/ejected.txt
    '';

  # True when path $1 in the project holds the same thing as path $2 in the tree.
  same = ''
    same() {
      if [ -L "$2" ]; then
        [ -L "$1" ] && [ "$(readlink "$1")" = "$(readlink "$2")" ]
      else
        [ -e "$1" ] && [ ! -L "$1" ] && diff -r "$1" "$2" > /dev/null
      fi
    }
  '';

  mkSync = pkgs: tree:
    pkgs.writeShellApplication {
      name = "threnos-sync";
      runtimeInputs = [ pkgs.coreutils pkgs.diffutils pkgs.findutils pkgs.gnugrep ];
      text = ''
        tree=${tree}
        owned_file=.threnos/owned
        ${recordsPython pkgs}/bin/python ${../tools/records}/check.py --settings .
        ${same}
        release() { chmod -R u+w "$1" 2> /dev/null || true; }

        previous=()
        if [ -f "$owned_file" ]; then mapfile -t previous < "$owned_file"; fi
        mapfile -t owned < <(grep . "$tree/owned.txt" || true)
        mapfile -t ejected < <(grep . "$tree/ejected.txt" || true)

        contains() { local needle=$1; shift; local each; for each in "$@"; do [ "$each" = "$needle" ] && return 0; done; return 1; }

        for entry in "''${previous[@]}"; do
          [ -n "$entry" ] || continue
          contains "$entry" "''${owned[@]}" && continue
          if [ -e "$entry" ] || [ -L "$entry" ]; then
            if contains "$entry" "''${ejected[@]}"; then
              [ -L "$entry" ] || release "$entry"
              echo "ejected  $entry"
            else
              release "$entry"
              rm -rf "$entry"
              echo "removed  $entry"
            fi
          fi
        done

        refused=0
        for entry in "''${owned[@]}"; do
          [ -n "$entry" ] || continue
          if { [ -e "$entry" ] || [ -L "$entry" ]; } && ! contains "$entry" "''${previous[@]}" && ! same "$entry" "$tree/$entry"; then
            echo "refused  $entry exists and differs. Set it to ejected in .threnos/config.toml, or remove it." >&2
            refused=1
          fi
        done
        [ "$refused" = 0 ] || exit 1

        for entry in "''${owned[@]}"; do
          [ -n "$entry" ] || continue
          if same "$entry" "$tree/$entry"; then continue; fi
          release "$entry"
          rm -rf "$entry"
          mkdir -p "$(dirname "$entry")"
          cp -R --no-preserve=mode,ownership "$tree/$entry" "$entry"
          [ -L "$entry" ] || chmod -R a-w "$entry"
          echo "wrote    $entry"
        done

        seeded_file=.threnos/seeded
        seeded_before=()
        if [ -f "$seeded_file" ]; then mapfile -t seeded_before < <(grep -v '^#' "$seeded_file" | grep . || true); fi
        mapfile -t skip < <(grep . "$tree/seedskip.txt" || true)
        seeded_now=("''${seeded_before[@]}")
        while IFS= read -r seed; do
          seed=''${seed#./}
          if contains "$seed" "''${skip[@]}"; then
            continue
          elif contains "$seed" "''${seeded_before[@]}"; then
            if [ ! -e "$seed" ]; then
              echo "skipped  $seed was seeded before and is gone. Remove its line from $seeded_file to restore it."
            fi
          else
            if [ ! -e "$seed" ]; then
              mkdir -p "$(dirname "$seed")"
              cp --no-preserve=mode,ownership "$tree/seed/$seed" "$seed"
              echo "seeded   $seed"
            fi
            seeded_now+=("$seed")
          fi
        done < <(cd "$tree/seed" && find . -type f | sort)
        mkdir -p .threnos
        {
          echo "# Paths that sync has seeded or found in place. Sync does not seed them again."
          echo "# Remove a line and run sync to restore that file if it is missing."
          printf '%s\n' "''${seeded_now[@]}" | grep . | sort -u || true
        } > "$seeded_file"

        mkdir -p .threnos
        printf 'local.toml\n' > .threnos/.gitignore
        [ -f "$owned_file" ] && release "$owned_file"
        printf '%s\n' "''${owned[@]}" | sort > "$owned_file"
      '';
    };

  markdownPython = pkgs: pkgs.python3.withPackages (ps: [ ps.mdformat ps.mdformat-gfm ps.mdformat-frontmatter ps.pyyaml ]);

  devPackages = pkgs: [
    pkgs.git
    pkgs.gh
    pkgs.jq
    pkgs.just
    pkgs.lychee
    pkgs.markdownlint-cli2
    (markdownPython pkgs)
    pkgs.osv-scanner
    pkgs.uv
    pkgs.vale
  ];

  recordsPython = pkgs: pkgs.python3.withPackages (ps: [ ps.pyyaml ]);

  # Records one approval in .threnos/approvals.yaml. Run it from the project root.
  mkApprove = pkgs: pkgs.writeShellApplication {
    name = "threnos-approve";
    runtimeInputs = [ pkgs.git ];
    text = ''
      exec ${recordsPython pkgs}/bin/python ${../tools/records}/approve.py "$@"
    '';
  };

  # Runs the records check on the working tree, which nix flake check cannot see until files are staged.
  # Warns about untracked files that Git does not ignore. flags come before the user's own, such as --framework.
  mkRecords = pkgs: flags: pkgs.writeShellApplication {
    name = "threnos-records";
    runtimeInputs = [ pkgs.git ];
    text = ''
      root=$(git rev-parse --show-toplevel)
      cd "$root"
      if [ ! -f flake.nix ]; then
        echo "records: no flake.nix at the repository root $root. Run this from a Threnos project." >&2
        exit 1
      fi
      git ls-files --others --exclude-standard | while read -r file; do
        echo "warning: $file is untracked, so nix flake check cannot see it until it is staged" >&2
      done
      exec ${recordsPython pkgs}/bin/python ${../tools/records}/check.py ${flags} "$@" .
    '';
  };

  mkChecks = { pkgs, src, resolved, tree, recipes }: {
    threnos-records = pkgs.runCommand "threnos-records" { } ''
      ${recordsPython pkgs}/bin/python ${../tools/records}/check.py ${src}
      touch $out
    '';

    threnos-drift = pkgs.runCommand "threnos-drift" { nativeBuildInputs = [ pkgs.diffutils ]; } ''
      ${same}
      cd ${src}
      status=0
      while read -r entry; do
        [ -n "$entry" ] || continue
        if ! same "$entry" ${tree}/"$entry"; then
          echo "drift: $entry differs from Threnos. Run: nix run .#sync" >&2
          status=1
        fi
      done < ${tree}/owned.txt
      ${lib.concatMapStrings (name: ''
        for entry in .agents/skills/${name} .claude/skills/${name}; do
          if [ -e "$entry" ] || [ -L "$entry" ]; then
            echo "drift: $entry should be absent because ${name} is off. Run: nix run .#sync" >&2
            status=1
          fi
        done
      '') resolved.off}
      [ "$status" = 0 ]
      touch $out
    '';

    threnos-recipes = pkgs.runCommand "threnos-recipes" { nativeBuildInputs = [ pkgs.just ]; } ''
      found=" $(just --justfile ${src}/justfile --summary) "
      status=0
      for recipe in ${toString recipes}; do
        case "$found" in
          *" $recipe "*) ;;
          *) echo "justfile has no recipe named $recipe" >&2; status=1 ;;
        esac
      done
      [ "$status" = 0 ]
      touch $out
    '';
  };

  # The outputs a project flake exposes for each system.
  # devShell is { packages, env, shellHook }. Its packages add to devPackages, and env sets variables in the shell.
  # packages holds the project's own outputs and may not use the name threnos-tree.
  mkProject = { pkgs, src, recipes ? [ "check" "mutate" "mutate-plan" "mutate-summary" "mutate-report" ], devShell ? { }, packages ? { } }:
    let
      resolved = resolve (src + "/.threnos/config.toml");
      tree = mkTree pkgs resolved;
    in
    {
      devShell = pkgs.mkShell ({
        packages = devPackages pkgs ++ (devShell.packages or [ ]);
        shellHook = devShell.shellHook or "";
      } // (devShell.env or { }));
      apps.sync = {
        type = "app";
        program = lib.getExe (mkSync pkgs tree);
      };
      apps.approve = {
        type = "app";
        program = lib.getExe (mkApprove pkgs);
      };
      apps.records = {
        type = "app";
        program = lib.getExe (mkRecords pkgs "");
      };
      packages = assert lib.assertMsg (!(packages ? threnos-tree)) "packages.threnos-tree is reserved for the Threnos sync tree";
        packages // { threnos-tree = tree; };
      checks = mkChecks { inherit pkgs src resolved tree recipes; };
    };
in
{
  inherit resolve mkTree mkSync mkApprove mkRecords mkChecks mkProject devPackages recordsPython markdownPython registry;
}
