# SWF-to-H5 Pipeline

Use this branch for Flash. Apply the shared [intake](intake.md) first, including when the
movie came from an Android container. Preserve any existing game layout. The examples below
use [Anti-SWF](https://github.com/AaronXu-Lab/Anti-SWF) conventions. Run them from the game
repository after confirming each tool exists. The bundled input probe works independently.
For a narrow extraction or diagnosis, use only the relevant sections.

## Contents

1. Intake and source preservation
2. Baseline runtime capture
3. Static inventory
4. Asset and script extraction
5. Obfuscation assessment and recovery
6. Strategy decision
7. Behavioral model
8. Asset preparation
9. Native H5 implementation
10. Differential validation
11. Delivery and cleanup

## 1. Intake and source preservation

Choose a stable lowercase kebab-case `GAME_ID`. In Anti-SWF keep immutable inputs in
`swfs/<game>/`, final code and regression tests in `h5/<game>/`, durable findings in `docs/`,
and disposable work under `temp/<game>/`. Keep vendor tools separate from runtime imports.

```bash
GAME_ID="example-game"
mkdir -p "swfs/$GAME_ID" "h5/$GAME_ID" \
  "temp/$GAME_ID/work" "temp/$GAME_ID/validation"
```

Copy original SWFs into `swfs/$GAME_ID/`. Do not edit them in place. Identify the main SWF
and every supplied resource SWF. Record for each file:

- relative filename and role;
- SHA-256 hash;
- known source or acquisition note;
- whether the file is main, preload, resource, language, or level data.

Store these fields in `swfs/$GAME_ID/manifest.json` using the shared relative-path
[manifest](intake.md). Recheck its hashes before delivery. For asset-only work, deliver
the requested clean exports with symbol, dimensions, frame order and provenance.

## 2. Baseline runtime capture

Capture an original run where available. Use an isolated local Ruffle harness with outside
networking denied. Label player/version and distinguish player behavior from native Flash.
Keep required local resource loads available and inspect failed requests.

Capture at least:

- loading and title screens;
- help/instructions;
- normal movement and input timing;
- every special mechanic;
- score and item collection;
- death, game over, restart, and completion;
- animation frame order and audio cues;
- visible dimensions and responsive behavior.

Record console errors, network requests, missing files, redirects, and any domain checks.
Put disposable captures in `temp/$GAME_ID/validation/`; promote durable findings to `docs/`
or `h5/$GAME_ID/README.md`.

## 3. Static inventory

The bundled [game_probe.py](../scripts/game_probe.py) reports stage bounds and top-level tag
counts. Keep the signed stage origin as well as its dimensions. In Anti-SWF the project tools
also show the header, exported symbols and tag details.

```bash
python3 "$SKILL_DIR/scripts/game_probe.py" "swfs/$GAME_ID/main.swf"
python3 tools/scripts/swfhead.py "swfs/$GAME_ID/main.swf"
```

Record compression (`FWS`, `CWS`, or `ZWS`), SWF version, stage size, frame rate, frame count,
and ActionScript generation. `DoABC` indicates AS3; `DoAction`/`DoInitAction` indicates
AS1/AS2. A missing top-level action tag alone cannot classify the movie.

List top-level tags and exported symbols:

```bash
python3 tools/scripts/swftags.py list "swfs/$GAME_ID/main.swf"
python3 tools/scripts/swfmanifest.py "swfs/$GAME_ID/main.swf"
```

Search decompressed strings for `.swf`, `http`, `.php`, `.aspx`, `loadMovie`,
`sendAndLoad`, and score endpoints. Runtime-loaded resource SWFs are part of the input set;
missing one commonly produces an apparently blank game.

## 4. Asset and script extraction

Set reusable paths:

```bash
SWF="swfs/$GAME_ID/main.swf"
OUT="temp/$GAME_ID/work/extract"
FFDEC="tools/vendor/ffdec/ffdec.jar"
```

Use a trusted FFDec installation. The project wrapper below is optional outside Anti-SWF.
If unavailable, use equivalent exports in a local FFDec session. Inspect the supplied project
scripts before running them. Keep the source movies unchanged.

```bash
java -jar "$FFDEC" \
  -export image,shape,sprite,frame,text,sound \
  "$OUT/assets" "$SWF"
```

Export source and P-code separately:

```bash
java -jar "$FFDEC" -export script "$OUT/source" "$SWF"
java -jar "$FFDEC" -format script:pcode -export script "$OUT/pcode" "$SWF"
```

Inventory the results rather than copying everything into H5:

- `images/`: embedded bitmaps;
- `shapes/`: vector definitions;
- `sprites/`: MovieClip renders, often the best animation source;
- `frames/`: main timeline renders and scene references;
- `sounds/`: embedded audio;
- `texts/`: static text;
- `scripts/__Packages/`: AS1/2 game classes;
- `scripts/frame_*`: main timeline actions;
- `scripts/DefineSprite_*`: nested timeline actions;
- `scripts/DefineButton2_*`: button actions.

Large sequences of empty main frames usually mean the game is assembled by script with
`attachMovie`; inspect classes and exported symbol names instead of assuming no content.

## 5. Obfuscation assessment and recovery

Search the first source export:

```bash
rg -n '§§push|§§pop|§§constant|invalid_utf8|while\(true\)' "$OUT/source/scripts"
```

For AS1/AS2 with flattened control flow, Anti-SWF provides a conservative wrapper.

```bash
tools/scripts/decompile-as2.sh "$SWF" "$OUT/deob-safe"
```

It intentionally enables execution-based deobfuscation and constant resolution while
disabling aggressive renaming and deletion. Compare outputs by:

- number of `.as` files;
- method count in the main game class;
- presence of map/item/data classes;
- remaining dispatcher loops;
- semantic readability of key methods;
- P-code constant pools where source looks syntactically valid but nonsensical.

Prefer structurally complete output with a few strange names over clean-looking output that
lost methods. For AS3, use FFDec's AS3 deobfuscation path and compare class structure.

## 6. Strategy decision

Choose one primary delivery strategy:

### Native H5 rewrite

Choose when data and state transitions are recoverable, future modification matters, or the
final package must have no Flash runtime.

### Ruffle shell

Choose when keeping the original movie and using a compatible player meets the delivery goal.
Inventory external SWFs. Keep reusable tooling under `tools/vendor/`. Package a pinned local
Ruffle runtime, its required binary resources, and the authorized SWFs under the game directory.
Resolve dynamic loads from the expected base and deny unrequested external calls. Test actual
controls, focus, timing, sound and restart. Skip native reconstruction in sections 7–9 unless
specifically needed. Use [browser delivery](h5-delivery.md) and sections 10–11 below.

### Asset-only extraction

Choose when the request is only to recover art or sound. Do not invent a gameplay rewrite.

Document the decision and its tradeoffs.

## 7. Behavioral model

Before drawing the game, extract a behavioral specification:

- frame rate and fixed-step duration;
- game states and transitions;
- input down/up semantics;
- map generation and difficulty progression;
- movement constants, gravity, speed caps, and scroll speed;
- collision markers and hit shapes;
- scoring formulas and item encodings;
- animation labels and frame ranges;
- sound names and trigger moments;
- persistence and remote calls.

Use named MovieClip markers and placement matrices as authoritative coordinates. Convert all
twips explicitly. Keep a table mapping original names to H5 names.

Use the shared [provenance ledger](verification.md) for each rule, constant, method, input,
timer, trigger, transition and persistence path. Identify its ActionScript method, timeline,
button action, tag geometry or baseline capture. Follow the [Flash recovery notes](pitfalls.md)
when investigating a missing action, suspicious export, blank screen or collision offset.

## 8. Asset preparation

For every runtime asset:

1. Identify the correct symbol or child sprite, not merely the most obvious exported parent.
2. Record frame count, canvas dimensions, alpha bounding box, and registration point.
3. Inspect a contact sheet for unexpected effects, duplicated frames, clipping, or jitter.
4. If a parent timeline contains a transient sibling effect, export the clean child sprite or
   patch a copy of the SWF/XML under `temp/` and re-export.
5. Preserve originals and keep cleaning reproducible in notes or scripts.
6. Copy only final cleaned files into `h5/$GAME_ID/assets/`.

Do not infer the registration point as `width / 2, height / 2`. Derive it from shape bounds,
timeline matrices, marker clips, or differential pixel coordinates.

When scalable shapes or glyphs exist, retain them through the final transform. Preserve
fill rules, masks, color transforms, blend order and intentional held frames. Use the shared
[HD and atlas checks](hd-assets.md) for scaling, packing and inspection.

## 9. Native H5 implementation

Implement the [shared H5 runtime](h5-port.md) using the recovered stage, action order and
fixed frame interval. Preserve frame labels, easing, scheduled callbacks, child timeline
clocks and button actions. Distinguish a stopped child from a paused game. Preserve the
original Flash `hitTest` overload, registration point and full parent matrix chain. Add
one exact hit and a nearby miss for every changed collision. Attach the browser adapters
only after testing the simulation and renderer independently.

## 10. Differential validation

Compare the original timeline and the selected runtime at equivalent phases. For example,
sample after frame actions on both sides, preserve both delayed effects and repeated frames,
and use [trace comparison](replay.md) when independent state samples are available. For
Ruffle or visual-only evidence compare recorded input, event order and rendered frames.
Audit the ledger against the executable result, including every unresolved approximation.

## 11. Delivery and cleanup

Use [verification](verification.md) and [browser delivery](h5-delivery.md). In Anti-SWF,
preserve the game README and root game index, keep permanent tests under
`h5/<game>/tests/` and leave disposable exports in the ignored workspace. A clean delivery
copy must run with no access to `swfs/`, `tools/` or `temp/`.
