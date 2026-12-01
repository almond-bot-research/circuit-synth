"""The `cs` umbrella CLI: every recurring circuit-synth workflow as a command.

Agents and humans working in a design repo should reach for these instead of
writing ad-hoc scripts:

  cs build <design_dir>                regenerate schematic + netlists
  cs pcb sync ...                      update the .kicad_pcb from the schematic
  cs pcb apply-layouts ...             seed a board from package layouts
  cs pcb compare ...                   verify connectivity against a reference board
  cs pcb extract-footprints ...        lift footprints out of a board
  cs pcb fab ...                       export the fabrication and assembly package
  cs pcb route ...                     apply a hand-written routing.py (not an autorouter)
  cs pcb pads|drc|render ...           inspect a board without opening pcbnew
  cs pcb weave ...                     fibre-weave check: what the fast pairs still run along the board's axes
  cs bom export ...                    write the BOM CSV
  cs bom verify ...                    check sourcing and stock against DigiKey/Mouser
  cs circuithub login|upload|quote ... CircuitHub fab + assembly: upload, BOM, quotes
  cs parts search|detail|datasheet     pick parts from live distributor data
  cs parts import <LCSC_ID>            onboard a part (symbol/footprint/3D/datasheet)
  cs parts model <part_dir> --from ... install a manufacturer 3D model into a part
  cs parts min-symbol                  generate a minimal box symbol
  cs sim run <design_or_fw_dir>        run firmware simulation suites (firmware on Linux vs part models)
  cs sim pinmap <header> <netlist>     check firmware pin macros against the netlist
  cs sim parts | csrc                  list part models / locate the C simulation runtime
  cs sim check <design_dir>            netlist checks: levels, straps, I2C, rails, budget, crystals, decoupling
  cs sim analog <design_dir>           ngspice testbenches wired from the netlist (corners, Monte Carlo)
  cs sim channel <design_dir>          loss estimates of the high-speed channels from stack-up and lengths
  cs sim models                        list the board-simulation part models and what each captures
  cs sim all <design_dir>              check + analog + channel, one summary
  cs docs snapshot                     snapshot a web page to markdown
  cs setup-kicad                       register ${CIRCUIT_SYNTH_LIB} for the KiCad GUI
  cs kicad-py                          run any script under a pcbnew-capable Python

The `cs pcb` commands re-execute their implementation scripts under a Python
that can import pcbnew (KiCad's bundled interpreter on macOS, the system one
on Linux) because pcbnew is not installable into a normal venv.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import click

from circuit_synth.library import ENV_VAR, ensure_env, library_root


def _pcb_script(name: str, args: list[str]) -> None:
    """Run one of the pcb/scripts under a pcbnew-capable interpreter."""
    from circuit_synth.pcb import scripts
    from circuit_synth.pcb.scripts.kicadpcb import find_kicad_cli, find_kicad_python

    ensure_env()
    env = os.environ.copy()
    env.setdefault("KICAD_CLI", find_kicad_cli())
    script = Path(scripts.__path__[0]) / name
    res = subprocess.run([find_kicad_python(), str(script), *args], env=env)
    sys.exit(res.returncode)


@click.group()
def cli() -> None:
    """circuit-synth workflows for design repos."""


# -------------------------------------------------------------------- build

@cli.command()
@click.argument("design_dirs", nargs=-1, required=True, type=click.Path(exists=True, file_okay=False))
def build(design_dirs: tuple[str, ...]) -> None:
    """Regenerate the KiCad project(s) by running each design's build.py."""
    for design_dir in design_dirs:
        script = Path(design_dir) / "build.py"
        if not script.exists():
            raise SystemExit(f"no build.py in {design_dir}")
        res = subprocess.run([sys.executable, str(script)])
        if res.returncode != 0:
            sys.exit(res.returncode)


# ---------------------------------------------------------------------- pcb

@cli.group()
def pcb() -> None:
    """Board tools (run under KiCad's pcbnew Python)."""


@pcb.command("sync")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
def pcb_sync(project_dir: str, build_name: str) -> None:
    """Create/update the .kicad_pcb from the generated schematic.

    Adds/removes/swaps footprints, assigns pad nets, copies part fields,
    refreshes each footprint's 3D models from its library footprint and
    normalizes their paths. Placement and routing are preserved. Parts
    marked DNP=True in Python keep their footprint and get pcbnew's "Do not
    populate" attribute. Applies what build.py declared about the board
    (copper layer count, stack-up, the design's own net classes).
    """
    _pcb_script("sync_pcb.py", [str(Path(project_dir).resolve()), build_name])


@pcb.command("apply-layouts")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.argument("mappings", nargs=-1, required=True)
@click.option("--force", is_flag=True, help="Re-apply even over existing groups.")
def pcb_apply_layouts(project_dir: str, build_name: str, mappings: tuple[str, ...], force: bool) -> None:
    """Copy package layouts onto the board as groups.

    MAPPINGS are <instance>=<package_layout_dir>:<source_prefix>, e.g.
    mcu=packages/mcu/layouts/rp2354a:main
    """
    args = [str(Path(project_dir).resolve()), build_name, *mappings]
    if force:
        args.append("--force")
    _pcb_script("apply_package_layouts.py", args)


@pcb.command("fab")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--zip", "zip_path", default="", help="Also write the package as a zip here.")
@click.option(
    "--package",
    "package_dir",
    default="",
    type=click.Path(file_okay=False),
    help="Also write <name>_fab.zip (for the board fab) and <name>_assembly.zip "
    "(for the assembler) into this directory.",
)
def pcb_fab(project_dir: str, build_name: str, zip_path: str, package_dir: str) -> None:
    """Write the fabrication and assembly package to <project_dir>/fab/.

    X2 gerbers (all layers, silkscreen clipped by the solder mask), drill
    files for plated and non-plated holes with their maps, position CSV,
    IPC-2581 with MPN/MFR/DigiKey columns and the board's designators, the
    BOM CSV, a README.txt, and the ECAD sources (board/project/rules).
    Gerbers, drill and position files are in mm from the lower-left corner
    of the board outline, Y up; the board file itself is not changed.
    Aborts on DRC errors and warns on paste/fiducial/MPN issues the
    assembler would flag. Do-not-populate parts are left out of the
    position file and the BOM, flagged in the IPC-2581, and listed in
    <build>-dnp.csv.

    <build>.assembly.pdf and the files under assembly/ in the layout
    directory go into the package as documents for the assembler.

    --zip archives all of fab/. --package writes the two archives to hand
    out, named from the board's title block (title, revision, date) or,
    when that is empty, from the build name.
    """
    from circuit_synth.manufacturing.bom_csv import export as bom_export_fn

    bom_export_fn(Path(project_dir).resolve(), build_name)
    args = [str(Path(project_dir).resolve()), build_name]
    if zip_path:
        args += ["--zip", zip_path]
    if package_dir:
        args += ["--package", package_dir]
    _pcb_script("fab_export.py", args)


@pcb.command("compare")
@click.argument("reference_board", type=click.Path(exists=True, dir_okay=False))
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.argument("ref_map", type=click.Path(exists=True, dir_okay=False))
def pcb_compare(reference_board: str, project_dir: str, build_name: str, ref_map: str) -> None:
    """Verify schematic connectivity against a reference board's pad nets."""
    _pcb_script(
        "compare_to_board.py",
        [reference_board, str(Path(project_dir).resolve()), build_name, ref_map],
    )


@pcb.command("extract-footprints")
@click.argument("board", type=click.Path(exists=True, dir_okay=False))
@click.argument("specs", nargs=-1, required=True)
def pcb_extract_footprints(board: str, specs: tuple[str, ...]) -> None:
    """Lift footprints out of a board into part dirs.

    SPECS are <ref>=<out_dir>:<footprint_name>.
    """
    _pcb_script("extract_footprints.py", [str(Path(board).resolve()), *specs])


@pcb.command("route")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--routing", "routing", type=click.Path(exists=True, dir_okay=False), default=None,
              help="Routing file (default: <project_dir>/routing.py).")
@click.option("--no-fill", is_flag=True, help="Skip the zone refill.")
@click.option("--lengths", "lengths", multiple=True, metavar="PATTERN",
              help="Print the routed length (total, via count, share per layer, via heights, pad "
              "lengths, match groups) of the nets matching PATTERN, e.g. 'UPHY_*' or '*' for all "
              "(repeatable).")
def pcb_route(project_dir: str, build_name: str, routing: str | None, no_fill: bool,
              lengths: tuple[str, ...]) -> None:
    """Apply a hand-written routing file (tracks, vias, zones) to the board.

    Not an autorouter: routing.py defines route(r) and lists every trace
    as waypoints (pads or coordinates, joined with 45 degree doglegs, or
    after "direct" with one segment at any angle), on any of the board's
    copper layers ("via:In7.Cu" changes layer), and differential pairs as
    one centre-line (r.pair), with "zigzag" before a waypoint for a hop
    laid out 12 degrees off the board's axes (fibre weave; see
    cs pcb weave). Widths, pair gaps and
    via sizes come from the net's class when the design declares its own
    net classes. The copper it creates lives in one board group,
    `routing`, which is rebuilt on every run; everything else on the
    board is left alone. Each pair's lengths and skew are printed.
    Length matching is planned in routing.py too: skew bumps and meanders
    on the segments it names, sized by the tool, and match groups
    (r.match). Exits 1 when a match group is out of tolerance.
    See circuit_synth/pcb/scripts/route_pcb.py for the Router API.
    """
    args = [str(Path(project_dir).resolve()), build_name]
    args.append(str(Path(routing).resolve()) if routing else str(Path(project_dir).resolve() / "routing.py"))
    if no_fill:
        args.append("--no-fill")
    args += [f"--lengths={pattern}" for pattern in lengths]
    _pcb_script("route_pcb.py", args)


def _board_path(project_dir: str, build_name: str) -> str:
    return str(Path(project_dir).resolve() / f"{build_name}.kicad_pcb")


@pcb.command("pads")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--ref", "refs", multiple=True, help="Only these footprints (repeatable).")
@click.option("--net", "nets", multiple=True, help="Only these nets (repeatable).")
@click.option("--box", default=None, help="Only pads inside x0,y0,x1,y1 (mm).")
def pcb_pads(project_dir: str, build_name: str, refs: tuple[str, ...], nets: tuple[str, ...], box: str | None) -> None:
    """List pads (REF.PAD, pin function, net, x, y, layer, size)."""
    args = ["pads", _board_path(project_dir, build_name)]
    if refs:
        args += ["--ref", *refs]
    if nets:
        args += ["--net", *nets]
    if box:
        args += ["--box", box]
    _pcb_script("board_inspect.py", args)


@pcb.command("drc")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--all", "all_severities", is_flag=True, help="Include warnings.")
@click.option("--limit", default=40, show_default=True, help="Max items listed per section.")
def pcb_drc(project_dir: str, build_name: str, all_severities: bool, limit: int) -> None:
    """Run DRC and print violations and unrouted items with coordinates."""
    args = ["drc", _board_path(project_dir, build_name), "--limit", str(limit)]
    if all_severities:
        args.append("--all")
    _pcb_script("board_inspect.py", args)


@pcb.command("weave")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--net", "nets", multiple=True, metavar="PATTERN",
              help="Check the nets matching PATTERN, e.g. 'PEX_*' (repeatable).")
@click.option("--class", "classes", multiple=True, metavar="NAME",
              help="Check the nets in this net class, e.g. DIFF_85R (repeatable; * and ? allowed).")
@click.option("--angle", type=float, default=None,
              help="Track less than this many degrees off the x or y axis is on the weave [default: 10].")
@click.option("--max-run", type=float, default=None,
              help="Longest on-weave run allowed, mm [default: 5].")
@click.option("--max-total", type=float, default=None,
              help="Most on-weave track allowed per net, mm [default: 10].")
@click.option("--breakout", type=float, default=None,
              help="Track within this many mm of the net's own pads is breakout: reported, not counted "
              "[default: 6.5].")
@click.option("--exclude", "boxes", multiple=True, metavar="x0,y0,x1,y1",
              help="Track inside this box (board mm) is reported and not counted, e.g. a tuning section "
              "(repeatable).")
@click.option("--json", "json_path", type=click.Path(dir_okay=False), default=None,
              help="Also write the report as JSON here.")
def pcb_weave(project_dir: str, build_name: str, nets: tuple[str, ...], classes: tuple[str, ...],
              angle: float | None, max_run: float | None, max_total: float | None, breakout: float | None,
              boxes: tuple[str, ...], json_path: str | None) -> None:
    """Fibre-weave check: how much of each fast net runs along the board's axes.

    The glass weave of the laminate lies along x and y; a pair routed along
    an axis picks up intra-pair skew from it. The module makers' design
    guides ask for zig-zag routing instead, 10 degrees or more off the
    axes (NVIDIA: mandatory for PCIe Gen4). cs pcb route lays that out for
    a pair hop marked "zigzag"; this checks the finished board.

    Per net: total track length, the length less than --angle off an axis
    (on the weave), the longest such run joined end to end on one layer,
    and FAIL when the run is over --max-run or the on-weave length over
    --max-total. Track near the net's own pads (--breakout) and inside an
    --exclude box is listed in columns of its own and not counted.
    Without --net / --class every routed differential pair (..._P / ..._N,
    ...+ / ...-) is checked. Exits 1 when a net fails.
    See circuit_synth/pcb/scripts/weave_check.py.
    """
    args = [str(Path(project_dir).resolve()), build_name]
    for pattern in nets:
        args += ["--net", pattern]
    for name in classes:
        args += ["--class", name]
    for flag, value in (("--angle", angle), ("--max-run", max_run), ("--max-total", max_total),
                        ("--breakout", breakout)):
        if value is not None:
            args += [flag, str(value)]
    for box in boxes:
        args += ["--exclude", box]
    if json_path:
        args += ["--json", str(Path(json_path).resolve())]
    _pcb_script("weave_check.py", args)


@pcb.command("render")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.argument("out", type=click.Path(dir_okay=False))
@click.option("--box", default=None, help="Region x0,y0,x1,y1 in board mm (default: whole page).")
@click.option("--layers", default="F.Cu,B.Cu,Edge.Cuts", show_default=True)
@click.option("--px", default=1600, show_default=True, help="Output width in pixels.")
def pcb_render(project_dir: str, build_name: str, out: str, box: str | None, layers: str, px: int) -> None:
    """Render the board, or a region of it, to PNG or SVG."""
    args = ["render", _board_path(project_dir, build_name), str(Path(out).resolve()),
            "--layers", layers, "--px", str(px)]
    if box:
        args += ["--box", box]
    _pcb_script("board_inspect.py", args)


@cli.command("kicad-py", context_settings={"ignore_unknown_options": True})
@click.argument("script", type=click.Path(exists=True, dir_okay=False))
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def kicad_py(script: str, args: tuple[str, ...]) -> None:
    """Run an arbitrary script under a pcbnew-capable Python."""
    from circuit_synth.pcb.scripts.kicadpcb import find_kicad_cli, find_kicad_python

    ensure_env()
    env = os.environ.copy()
    env.setdefault("KICAD_CLI", find_kicad_cli())
    res = subprocess.run([find_kicad_python(), script, *args], env=env)
    sys.exit(res.returncode)


# ---------------------------------------------------------------------- bom

@cli.group()
def bom() -> None:
    """BOM export and sourcing verification."""


@bom.command("export")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
def bom_export(project_dir: str, build_name: str) -> None:
    """Write <build>.bom.csv from the build's canonical circuit JSON.

    Columns: Refs, Qty, Value, Package, Manufacturer, MPN, DigiKey, Mouser,
    LCSC. Parts with no MPN and parts marked DNP=True are left out.
    """
    from circuit_synth.manufacturing.bom_csv import export

    export(Path(project_dir).resolve(), build_name)


@bom.command("verify")
@click.argument("builds", nargs=-1)
@click.option("--only", help="Check a single MPN.")
@click.option(
    "--low-stock",
    type=click.IntRange(min=0),
    default=100,
    show_default=True,
    metavar="BOARDS",
    help="Warn when a recorded listing's stock covers fewer than BOARDS boards "
    "(stock < BOARDS x the part's per-board quantity). 0 turns the warning off.",
)
def bom_verify(builds: tuple[str, ...], only: str | None, low_stock: int) -> None:
    """Check MPNs, distributor numbers and stock against DigiKey/Mouser.

    BUILDS are <project_dir> <build_name> pairs; with none given, every
    layouts/<build>/<build>.json project under the current directory is
    checked. Stock is read from the DigiKey/Mouser numbers the BOM records:
    a part fails when its DigiKey listing (the primary source) has no
    stock, or when no recorded listing has any; a backup listing at 0 or
    any listing below --low-stock is a warning. Lookup errors are warnings,
    never out of stock. Exits non-zero when any part fails.
    """
    from circuit_synth.manufacturing.sourcing_check import verify

    if len(builds) % 2:
        raise SystemExit("BUILDS must be <project_dir> <build_name> pairs")
    pairs = [(Path(builds[i]), builds[i + 1]) for i in range(0, len(builds), 2)]
    sys.exit(verify(pairs, only=only, low_stock=low_stock))


# ---------------------------------------------------------------------- sim

@cli.group()
def sim() -> None:
    """Simulation: firmware against part models (docs/FIRMWARE_SIM.md) and the board itself (docs/BOARD_SIM.md)."""


@sim.command("run")
@click.argument("path", type=click.Path(exists=True, file_okay=False))
@click.option("-k", "pattern", default=None, help="Only tests matching this substring.")
@click.option("-v", "verbose", is_flag=True, help="List every test.")
@click.option("--no-build", is_flag=True, help="Skip `make sim`.")
def sim_run(path: str, pattern: str | None, verbose: bool, no_build: bool) -> None:
    """Build and run the simulation suites in PATH (a firmware or design directory)."""
    from circuit_synth.fwsim import runner

    suites = runner.find_suites(path)
    if not suites:
        raise SystemExit(f"no simulation suite (a tests/ directory with test_*.py) in {path}")
    failed = 0
    for suite in suites:
        click.echo(f"== {suite}")
        failed += runner.run_suite(suite, pattern, verbose, build=not no_build) != 0
    sys.exit(1 if failed else 0)


@sim.command("pinmap")
@click.argument("header", type=click.Path(exists=True, dir_okay=False))
@click.argument("netlist", type=click.Path(exists=True, dir_okay=False))
@click.option("--mcu", required=True, help="Text in the MCU's value in the netlist, e.g. RP2354.")
@click.option("--prefix", default="PIN_", show_default=True, help="Pin macros are <prefix><net name>.")
@click.option("--unused", default=None, help="Macro listing the GPIOs the firmware treats as unconnected.")
def sim_pinmap(header: str, netlist: str, mcu: str, prefix: str, unused: str | None) -> None:
    """Check a firmware header's pin macros against the MCU's nets in a KiCad netlist."""
    from circuit_synth.fwsim import pinmap
    from circuit_synth.fwsim.netlist import Board

    board = Board(netlist)
    _, gpio_net = pinmap.mcu_gpio_nets(board, mcu)
    unused_set = pinmap.header_int_list(header, unused) if unused else None
    if unused and unused_set is None:
        raise SystemExit(f"{header} has no #define {unused} {{ ... }}")
    problems = pinmap.check_pin_macros(pinmap.header_defines(header), gpio_net, prefix=prefix, unused=unused_set)
    for p in problems:
        click.echo(p)
    connected = sum(1 for n in gpio_net.values() if not Board.unconnected(n))
    click.echo(f"{connected} MCU nets checked, {len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


@sim.command("parts")
def sim_parts() -> None:
    """List the device models that ship with circuit-synth."""
    from circuit_synth.fwsim.parts import MODELS

    for name, text in MODELS.items():
        click.echo(f"{name:12} {text}")


@sim.command("csrc")
def sim_csrc() -> None:
    """Print the directory of the C simulation runtime (cs_sim.h / cs_sim.c)."""
    from circuit_synth.fwsim import CSRC_DIR

    click.echo(str(CSRC_DIR))


def _board_setup(design_dir: str):
    """Config, board and analysis of a design directory with a sim/board.toml."""
    from loguru import logger

    from circuit_synth.boardsim import Analysis, Board, load_config

    logger.remove()
    try:
        config = load_config(design_dir)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc)) from exc
    board = Board.load(config.netlist)
    return config, board, Analysis(board, config)


def _board_report(
    report, verbose: bool, json_path: str | None, markdown: str | None
) -> None:
    click.echo(report.text(verbose))
    if json_path:
        report.save_json(json_path)
    if markdown:
        Path(markdown).write_text(report.markdown() + "\n")


@sim.command("check")
@click.argument("design_dir", type=click.Path(exists=True))
@click.option(
    "-k",
    "pattern",
    default=None,
    help="Only check groups whose name contains this text (several, separated by commas: any of them).",
)
@click.option(
    "-v",
    "verbose",
    is_flag=True,
    help="List every result, passes included, with notes.",
)
@click.option(
    "--json",
    "json_path",
    default=None,
    type=click.Path(dir_okay=False),
    help="Also write the results as JSON.",
)
@click.option(
    "--markdown",
    default=None,
    type=click.Path(dir_okay=False),
    help="Also write the results as markdown tables.",
)
@click.option(
    "--list", "list_checks", is_flag=True, help="List the check groups and exit."
)
def sim_check(
    design_dir: str,
    pattern: str | None,
    verbose: bool,
    json_path: str | None,
    markdown: str | None,
    list_checks: bool,
) -> None:
    """Netlist checks of DESIGN_DIR (needs sim/board.toml): everything the netlist and the data sheets decide."""
    from circuit_synth.boardsim import checks

    if list_checks:
        for name, text in checks.available().items():
            click.echo(f"{name:12} {text}")
        return
    _config, _board, an = _board_setup(design_dir)
    report = checks.run(an, pattern)
    _board_report(report, verbose, json_path, markdown)
    sys.exit(1 if report.failed else 0)


@sim.command("analog")
@click.argument("design_dir", type=click.Path(exists=True, file_okay=False))
@click.option(
    "-k",
    "pattern",
    default=None,
    help="Only testbenches whose name contains this text (several, separated by commas: any of them).",
)
@click.option(
    "--mc",
    default=0,
    show_default=True,
    help="Monte Carlo draws per testbench, on top of the corners.",
)
@click.option(
    "--seed", default=1, show_default=True, help="Seed of the Monte Carlo draws."
)
@click.option("--jobs", default=4, show_default=True, help="ngspice runs in parallel.")
@click.option(
    "--typ", "typ_only", is_flag=True, help="Typical corner only (quick look)."
)
@click.option(
    "--run",
    "runs",
    default=None,
    help="Only the runs whose label contains this text (comma-separated: any), e.g. mc17 or vin30: repeats one run of a plan with the same draw.",
)
@click.option(
    "--no-confirm",
    "no_confirm",
    is_flag=True,
    help="Do not repeat a run that fails a check on a finer time grid (by default the finer run's result is the one reported).",
)
@click.option(
    "--keep",
    default=None,
    type=click.Path(file_okay=False),
    help="Keep decks, logs and raw files here.",
)
@click.option(
    "--timeout",
    default=1800.0,
    show_default=True,
    help="Seconds allowed per ngspice run.",
)
@click.option(
    "-v",
    "verbose",
    is_flag=True,
    help="List every result, passes included, with notes.",
)
@click.option(
    "--json",
    "json_path",
    default=None,
    type=click.Path(dir_okay=False),
    help="Also write the results as JSON.",
)
@click.option(
    "--markdown",
    default=None,
    type=click.Path(dir_okay=False),
    help="Also write the results as markdown tables.",
)
@click.option(
    "--list", "list_benches", is_flag=True, help="List the testbenches and exit."
)
def sim_analog(
    design_dir: str,
    pattern: str | None,
    mc: int,
    seed: int,
    jobs: int,
    typ_only: bool,
    runs: str | None,
    no_confirm: bool,
    keep: str | None,
    timeout: float,
    verbose: bool,
    json_path: str | None,
    markdown: str | None,
    list_benches: bool,
) -> None:
    """Run the ngspice testbenches of DESIGN_DIR (sim/tb_*.py), wired from its netlist."""
    from circuit_synth.boardsim import bench

    if list_benches:
        for scenario in bench.load_scenarios(design_dir):
            runs = len(scenario.variants()) * len(scenario.corners)
            click.echo(
                f"{scenario.name:22} {runs:3} runs  {scenario.summary} ({scenario.file})"
            )
        return
    _config, board, an = _board_setup(design_dir)
    report = bench.run_scenarios(
        design_dir,
        board,
        an,
        only=pattern,
        mc=mc,
        seed=seed,
        jobs=jobs,
        keep=keep,
        corners=not typ_only,
        timeout=timeout,
        progress=lambda text: click.echo(text, err=True),
        runs=runs,
        confirm=not no_confirm,
    )
    _board_report(report, verbose, json_path, markdown)
    sys.exit(1 if report.failed else 0)


@sim.command("channel")
@click.argument("design_dir", type=click.Path(exists=True, file_okay=False))
@click.option(
    "-v",
    "verbose",
    is_flag=True,
    help="List every result, passes included, with notes.",
)
@click.option(
    "--json",
    "json_path",
    default=None,
    type=click.Path(dir_okay=False),
    help="Also write the results as JSON.",
)
@click.option(
    "--markdown",
    default=None,
    type=click.Path(dir_okay=False),
    help="Also write the results as markdown tables.",
)
def sim_channel(
    design_dir: str, verbose: bool, json_path: str | None, markdown: str | None
) -> None:
    """Loss of the high-speed channels of DESIGN_DIR from its stack-up and lengths (sim/channels.toml)."""
    from loguru import logger

    from circuit_synth.boardsim import channel

    logger.remove()
    try:
        report = channel.run(design_dir)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc)) from exc
    _board_report(report, verbose, json_path, markdown)
    sys.exit(1 if report.failed else 0)


@sim.command("models")
@click.argument("pattern", required=False)
@click.option(
    "-v",
    "verbose",
    is_flag=True,
    help="Also print each model's parameters with their data sheet spread.",
)
def sim_models(pattern: str | None, verbose: bool) -> None:
    """List the board-simulation part models: what each captures, what it leaves out, and its sources."""
    from loguru import logger

    from circuit_synth.boardsim.parts import PartModel, all_models

    logger.remove()
    for model in sorted(all_models(), key=lambda m: m.name.lower()):
        if pattern and pattern.lower() not in model.name.lower():
            continue
        kinds = []
        if model.pins:
            kinds.append("pin data")
        if (
            type(model).checks is not PartModel.checks
            or type(model).facts is not PartModel.facts
        ):
            kinds.append("configuration checks")
        if model.has_spice():
            kinds.append(
                f"SPICE ({model.fidelity.kind})" if model.fidelity else "SPICE"
            )
        click.echo(f"{model.name}: {model.summary}")
        click.echo(f"    has: {', '.join(kinds) or 'ratings only'}")
        if model.doc:
            click.echo(f"    source: {model.doc}")
        fid = model.fidelity
        if fid and model.has_spice():
            for line in fid.captures:
                click.echo(f"    captures: {line}")
            for line in fid.omits:
                click.echo(f"    leaves out: {line}")
            if fid.figures:
                click.echo(f"    data sheet figures: {'; '.join(fid.figures)}")
            click.echo(
                f"    origin: {fid.origin}"
                + (f"; licence: {fid.licence}" if fid.licence else "")
            )
        if verbose:
            for key, par in model.params.items():
                click.echo(
                    f"    {key} = {par.lo:g} / {par.typ:g} / {par.hi:g}  ({par.source})"
                )
    # Passive parts have no model class: their data is a table keyed by part number.
    from circuit_synth.boardsim import capdata

    for mpn, ind in sorted(capdata.INDUCTORS.items()):
        if pattern and pattern.lower() not in mpn.lower():
            continue
        click.echo(f"{mpn}: inductor data (DC resistance, saturation, self-resonance)")
        click.echo(f"    source: {ind.source}")
        click.echo(
            f"    captures: DC resistance {ind.dcr:g} Ohm; inductance falling with DC current ({ind.isat_drop * 100:.0f} % at {ind.isat:g} A, quadratic below)"
            if ind.isat
            else f"    captures: DC resistance {ind.dcr:g} Ohm"
        )
        if ind.rf:
            click.echo(
                f"    captures: impedance over frequency as an equivalent circuit fitted to the data sheet chart ({len(ind.rf.chart)} points, within {ind.rf.fit * 100:.1f} %): self-resonance and core loss"
            )
            click.echo(
                f"    leaves out: anything beyond the chart's last point ({max(f for f, _z in ind.rf.chart) / 1e6:g} MHz), part-to-part spread other than the inductance tolerance, temperature"
            )
        else:
            click.echo(
                "    leaves out: self-resonance and core loss (an ideal inductance with a series resistance)"
            )
        click.echo(
            "    origin: written here from the data sheet; no vendor model is used"
        )
    for mpn, cap in sorted(capdata.CAPS.items()):
        if pattern and pattern.lower() not in mpn.lower():
            continue
        click.echo(f"{mpn}: capacitor data" + (f" ({cap.note})" if cap.note else ""))
        if cap.bias:
            click.echo(f"    captures: capacitance over DC voltage ({cap.bias.source})")
        if cap.esr is not None:
            click.echo(
                f"    captures: series resistance {cap.esr:g} Ohm ({cap.esr_source})"
            )
        click.echo(
            "    leaves out: temperature, ageing, AC-voltage dependence; the series inductance is a per-technology assumption (0.5 nH ceramic, 5.7 nH polymer)"
        )


@sim.command("all")
@click.argument("design_dir", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--mc", default=0, show_default=True, help="Monte Carlo draws per testbench."
)
@click.option("--jobs", default=4, show_default=True, help="ngspice runs in parallel.")
@click.option(
    "--seed", default=1, show_default=True, help="Seed of the Monte Carlo draws."
)
@click.option(
    "--timeout",
    default=1800.0,
    show_default=True,
    help="Seconds allowed per ngspice run.",
)
@click.option(
    "--out",
    default=None,
    type=click.Path(file_okay=False),
    help="Write check.json, analog.json, channel.json and the markdown tables here. The checks are written "
    "as soon as they are done and every testbench as it finishes (analog.partial.json), so a run that is "
    "stopped keeps what it had. An empty file named 'stop' in this directory ends the run (exit code 3) "
    "when the testbench that is running has finished.",
)
@click.option(
    "--resume",
    is_flag=True,
    help="With --out: take the testbenches that an earlier, interrupted run left in analog.partial.json "
    "from there (same netlist, --mc and --seed) and run the rest.",
)
@click.option(
    "--first",
    "first",
    default=None,
    help="Run the testbenches whose name contains this text before the others (several, separated by "
    "commas, in that order). The reports keep the usual order.",
)
def sim_all(
    design_dir: str,
    mc: int,
    jobs: int,
    seed: int,
    timeout: float,
    out: str | None,
    resume: bool,
    first: str | None,
) -> None:
    """Netlist checks, analogue testbenches and channel estimates of DESIGN_DIR, with one summary."""
    import hashlib
    import json
    import os
    from dataclasses import asdict

    from circuit_synth.boardsim import bench, channel, checks
    from circuit_synth.boardsim.results import Result

    config, board, an = _board_setup(design_dir)
    if resume and not out:
        raise SystemExit("--resume needs --out: the earlier run's results are read from there")
    # What a partial result belongs to: results of another netlist or another plan must not be mixed in.
    key = {
        "netlist_md5": hashlib.md5(Path(config.netlist).read_bytes()).hexdigest(),
        "mc": mc,
        "seed": seed,
    }
    partial = Path(out) / "analog.partial.json" if out else None
    finished: dict[str, list[dict]] = {}
    if resume and partial is not None and partial.is_file():
        earlier = json.loads(partial.read_text())
        if {k: earlier.get(k) for k in key} != key:
            raise SystemExit(
                f"{partial} is of another run ({ {k: earlier.get(k) for k in key} }, now {key}): not resumed"
            )
        finished = dict(earlier.get("benches", {}))
        click.echo(f"resuming: {len(finished)} testbenches from {partial}", err=True)

    def save(report, name: str) -> None:
        Path(out).mkdir(parents=True, exist_ok=True)
        report.save_json(Path(out) / f"{name}.json")
        (Path(out) / f"{name}.md").write_text(report.markdown() + "\n")

    def keep(name: str, rows: list) -> None:
        if partial is None:
            return
        finished[name] = [asdict(row) for row in rows]
        partial.parent.mkdir(parents=True, exist_ok=True)
        tmp = partial.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({**key, "benches": finished}, indent=1, ensure_ascii=False)
        )
        os.replace(tmp, partial)
        # The way to stop a long run without losing the testbench that is running: an empty file OUT/stop.
        stop = partial.parent / "stop"
        if stop.exists():
            stop.unlink()
            click.echo(
                f"stopped after {name} because {stop} was there; --resume runs the rest",
                err=True,
            )
            sys.exit(3)

    reports = {"check": checks.run(an)}
    if out:
        save(reports["check"], "check")
    reports["analog"] = bench.run_scenarios(
        design_dir,
        board,
        an,
        mc=mc,
        jobs=jobs,
        seed=seed,
        timeout=timeout,
        progress=lambda text: click.echo(text, err=True),
        done={
            name: [Result(**row) for row in rows] for name, rows in finished.items()
        },
        on_scenario=keep,
        first=first,
    )
    try:
        reports["channel"] = channel.run(design_dir)
    except FileNotFoundError as exc:
        click.echo(f"channel: skipped ({exc})")
    failed = False
    for name, report in reports.items():
        click.echo(f"\n######## cs sim {name}")
        click.echo(report.text())
        failed |= report.failed
        if out:
            save(report, name)
    if partial is not None:
        partial.unlink(missing_ok=True)  # analog.json has it all now
    click.echo("\n######## summary")
    for name, report in reports.items():
        click.echo(f"{name:8} {report.summary()}")
    sys.exit(1 if failed else 0)


# --------------------------------------------------------------- circuithub

@cli.group()
def circuithub() -> None:
    """CircuitHub fabrication + assembly (api.circuithub.com).

    Sign in once with `login`; `upload` sends a layout's fab package as a
    project (first time) or a new revision, `quote` prices it, `order`
    previews and (with --confirm-total) places an order. The layout's
    circuithub.json records the project and orders; commit it.
    """


def _hub():
    from circuit_synth.manufacturing.circuithub import CircuitHub

    return CircuitHub()


def _layout(project_dir: str) -> Path:
    return Path(project_dir).resolve()


@circuithub.command("login")
@click.option("--scope", default="read design issues", show_default=True,
              help="Space-separated CircuitHub scopes; the sign-in page offers only access levels "
                   "within them (read = Read only, read design issues = Engineering).")
@click.option("--full", is_flag=True, help="Ask for Full access (adds ordering + billing; needed by `order`).")
@click.option("--port", default=8765, show_default=True, help="Loopback port for the redirect.")
@click.option("--no-listen", is_flag=True, help="Only print the URL; finish with --finish.")
@click.option("--timeout", default=300, show_default=True, help="Seconds to wait for the redirect.")
@click.option("--finish", "finish_url", default="", help="Complete sign-in from the redirect URL the browser landed on.")
def circuithub_login(scope: str, full: bool, port: int, no_listen: bool, timeout: int, finish_url: str) -> None:
    """Sign in to CircuitHub (OAuth in the browser; tokens in ~/.circuit_synth)."""
    from circuit_synth.manufacturing import circuithub as ch

    if full:
        scope = ch.FULL_SCOPE
    if finish_url:
        data = ch.finish_login(finish_url)
    elif not ch.login_flow(scope, port, listen=not no_listen, timeout=timeout):
        sys.exit(0 if no_listen else 1)
    else:
        data = ch._read_tokens()
    workspaces = ch.CircuitHub().get("/v1/workspaces").get("workspaces") or []
    click.echo(f"signed in (scope: {data.get('scope')}); workspaces: "
               + ", ".join(w["slug"] for w in workspaces))


@circuithub.command("logout")
def circuithub_logout() -> None:
    """Revoke the CircuitHub sign-in and delete the stored tokens."""
    from circuit_synth.manufacturing.circuithub import logout

    click.echo("signed out" + ("" if logout() else " (local tokens removed; revoke not confirmed)"))


@circuithub.command("token")
def circuithub_token() -> None:
    """Print a current access token (for curl against api.circuithub.com)."""
    click.echo(_hub().token())


@circuithub.command("workspaces")
def circuithub_workspaces() -> None:
    """List the CircuitHub workspaces this sign-in can use."""
    for w in _hub().get("/v1/workspaces").get("workspaces") or []:
        click.echo(f"{w['slug']:24} {w['name']}")


@circuithub.command("upload")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--workspace", default="", help="Workspace slug (first upload; recorded after).")
@click.option("--export-classification", "classification", default="",
              type=click.Choice(["", "NotExportControlled", "EAR99", "ECCN"]),
              help="Decided by the person responsible for the design (first upload; recorded after).")
@click.option("--eccn", default="", help="ECCN, with --export-classification ECCN.")
@click.option("--name", default="", help="Project name (first upload; default: the design dir name).")
@click.option("--source", default="ipc2581", show_default=True, type=click.Choice(["ipc2581", "kicad"]),
              help="ipc2581: fab/<build>.xml; kicad: the .kicad_pro/.kicad_pcb/.kicad_sch sources.")
@click.option("--fabrication-source", default="",
              type=click.Choice(["", "FabricationFromEdaData", "FabricationFromUserGerbers"]),
              help="Only when CircuitHub asks which data to fabricate from.")
def circuithub_upload(project_dir: str, build_name: str, workspace: str, classification: str, eccn: str,
                      name: str, source: str, fabrication_source: str) -> None:
    """Upload the build as a CircuitHub project, or a new revision of it.

    Sends the current fab package (run `cs pcb fab` first; a stale one is
    refused) with a BOM CSV in CircuitHub's column names, waits for the
    import, then marks DNP and no-MPN placements not fitted, applies the
    board settings in <project_dir>/circuithub.json (ENIG by default), and
    reports BOM lines CircuitHub could not resolve.
    """
    from circuit_synth.manufacturing import circuithub as ch

    layout = _layout(project_dir)
    hub = _hub()
    result = ch.upload(
        hub, layout, build_name, workspace=workspace,
        classification=ch.classification_body(classification, eccn) if classification else None,
        name=name, source=source, fabrication_source=fabrication_source,
    )
    click.echo(f"  revision {result.revision_number} imported: {result.web_url}")
    for a in result.assumptions:
        click.echo(f"  assumption: {ch.describe_assumption(a)}")
    ch.sync_dnp(hub, result.project_id, ch.wanted_dnp(layout, build_name))
    board = ch.apply_board(hub, result.revision_id, ch.load_project(layout).get("board") or {})
    for line in ch.board_summary(board):
        click.echo(line)
    _, lines = ch.bom_report(hub, result.project_id)
    for line in lines:
        click.echo(line)
    click.echo(f"  recorded in {layout / ch.PROJECT_FILE}")


@circuithub.command("status")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
def circuithub_status(project_dir: str, build_name: str) -> None:
    """Import status, board settings and unresolved BOM lines of the latest upload."""
    from circuit_synth.manufacturing import circuithub as ch

    layout = _layout(project_dir)
    hub = _hub()
    project, rev = ch.current_revision(layout, build_name)
    status = hub.get(f"/v1/projects/{project['projectId']}/status")
    click.echo(f"{project.get('projectName')} revision {rev['number']}: {status.get('status')}  {project.get('webUrl', '')}")
    for line in ch.board_summary(hub.get(f"/v1/revisions/{rev['revisionId']}/board")):
        click.echo(line)
    _, lines = ch.bom_report(hub, project["projectId"])
    for line in lines:
        click.echo(line)


@circuithub.command("board")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
def circuithub_board(project_dir: str, build_name: str) -> None:
    """Re-apply the board settings recorded in <project_dir>/circuithub.json.

    Edit its "board" object (PATCH field names from CircuitHub's board
    guide, e.g. surfaceFinish, boardThickness, soldermaskColor,
    fabricationOrigin) and run this; changing settings supersedes quotes.
    """
    from circuit_synth.manufacturing import circuithub as ch

    layout = _layout(project_dir)
    project, rev = ch.current_revision(layout, build_name)
    board = ch.apply_board(_hub(), rev["revisionId"], project.get("board") or {})
    for line in ch.board_summary(board):
        click.echo(line)


@circuithub.command("resolve")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--dry-run", is_flag=True, help="Show the choices without making them.")
def circuithub_resolve(project_dir: str, build_name: str, dry_run: bool) -> None:
    """Choose CircuitHub parts for unresolved BOM lines by the design's MPN.

    Only an exact MPN match from the same manufacturer is chosen; the rest
    are listed to pick by hand (circuithub.com, or PUT /v1/bom/<line>/part).
    """
    from circuit_synth.manufacturing import circuithub as ch

    layout = _layout(project_dir)
    project, _ = ch.current_revision(layout, build_name)
    left = ch.resolve_bom(_hub(), project["projectId"], ch.our_parts(layout, build_name), dry_run=dry_run)
    sys.exit(1 if left else 0)


@circuithub.command("quote")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--qty", "quantities", multiple=True, type=click.IntRange(1, 10000), required=True,
              help="Board quantity (repeatable); quote what you plan to order.")
@click.option("--csv", "csv_out", default="", type=click.Path(dir_okay=False), help="Also write the offers here.")
def circuithub_quote(project_dir: str, build_name: str, quantities: tuple[int, ...], csv_out: str) -> None:
    """Quote the latest uploaded revision; print offers, blockers and checkout links.

    A quote can take a few minutes. Quotes expire after an hour (or at the
    day's order cutoff). To order, open the chosen offer's checkout link.
    """
    from circuit_synth.manufacturing import circuithub as ch

    layout = _layout(project_dir)
    hub = _hub()
    project, rev = ch.current_revision(layout, build_name)
    bom = hub.get(f"/v1/projects/{project['projectId']}/bom")
    quotes = []
    for qty in quantities:
        click.echo(f"quoting {qty} ...")
        quote = hub.post("/v1/quotes", {"revisionId": rev["revisionId"], "quantity": qty}, timeout=330)
        quotes.append(quote)
        for line in ch.quote_report(quote, bom):
            click.echo(line)
    if csv_out:
        ch.write_quotes_csv(quotes, Path(csv_out))
        click.echo(f"offers -> {csv_out}")
    click.echo(f"to order: cs circuithub order {project_dir} {build_name} --offer <OFFER> (previews first)")
    sys.exit(0 if all(q.get("orderable") for q in quotes) else 1)


@circuithub.command("addresses")
@click.option("--workspace", required=True, help="Workspace slug.")
def circuithub_addresses(workspace: str) -> None:
    """List the workspace's saved shipping addresses (Full access)."""
    from circuit_synth.manufacturing import circuithub as ch

    try:
        items = ch.shipping_addresses(_hub(), workspace)
    except ch.CircuitHubError as err:
        raise SystemExit(ch.FULL_ACCESS_HINT if ch.needs_full_access(err) else str(err)) from err
    for a in items:
        click.echo(f"{a.get('id'):>8}  {ch.address_label(a)}")
    if not items:
        click.echo("no saved addresses; add one on circuithub.com")


@circuithub.command("order")
@click.argument("project_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("build_name")
@click.option("--offer", "offer_id", required=True, type=int, help="Offer id from `cs circuithub quote`.")
@click.option("--address", "address_id", default="", help="Shipping address id (default: the only/default one).")
@click.option("--shipping", "shipping_option", default="", help="Shipping option id (listed when omitted).")
@click.option("--payment", "payment_method", default="", help="Payment method id (default: the only/default one).")
@click.option("--po", "po_number", default="", help="Purchase order number to put on the order.")
@click.option("--confirm-total", default="",
              help="Place the order: the exact total the preview printed. Without it, only previews.")
def circuithub_order(project_dir: str, build_name: str, offer_id: int, address_id: str, shipping_option: str,
                     payment_method: str, po_number: str, confirm_total: str) -> None:
    """Preview an order for a quoted offer; with --confirm-total, place it.

    Without --confirm-total nothing is created or charged: the preview shows
    the address, shipping, payment method, tax and total. Re-run with
    --confirm-total <TOTAL> to submit for exactly that total. A submit is
    never retried (CircuitHub orders are not idempotent); if it fails
    mid-flight, check `cs circuithub orders` before trying again.
    Needs a Full access sign-in (`cs circuithub login --full`).
    """
    from circuit_synth.manufacturing import circuithub as ch

    layout = _layout(project_dir)
    hub = _hub()
    project, rev = ch.current_revision(layout, build_name)
    plan = ch.plan_order(hub, project["workspace"], rev["revisionId"], offer_id, address_id=address_id,
                         shipping_option=shipping_option, payment_method=payment_method)
    for line in ch.preview_report(plan.preview, plan.offer, plan.quote["quantity"], plan.address, plan.option, plan.method):
        click.echo(line)
    if not confirm_total:
        click.echo(f"nothing ordered. To place it: add --confirm-total {plan.total}")
        return
    order = ch.place_order(hub, plan, confirm_total, po_number=po_number)
    ch.record_order(layout, order, plan)
    click.echo(f"ORDER PLACED: {ch.order_line(order)}")
    click.echo(f"  recorded in {layout / ch.PROJECT_FILE}")


@circuithub.command("orders")
@click.option("--workspace", default="", help="Workspace slug (default: from PROJECT_DIR's circuithub.json).")
@click.argument("project_dir", required=False, type=click.Path(exists=True, file_okay=False))
def circuithub_orders(workspace: str, project_dir: str | None) -> None:
    """List the workspace's orders: status, value, payment, ship date, tracking."""
    from circuit_synth.manufacturing import circuithub as ch

    if not workspace and project_dir:
        workspace = ch.load_project(_layout(project_dir)).get("workspace", "")
    if not workspace:
        raise SystemExit("pass --workspace or a layout dir with circuithub.json")
    try:
        orders = _hub().get("/v1/orders", params={"workspace": workspace}).get("orders") or []
    except ch.CircuitHubError as err:
        raise SystemExit(ch.FULL_ACCESS_HINT if ch.needs_full_access(err) else str(err)) from err
    for o in orders:
        click.echo(ch.order_line(o))
    if not orders:
        click.echo("no orders")


# -------------------------------------------------------------------- parts

@cli.group()
def parts() -> None:
    """Part selection against live DigiKey/Mouser catalog data."""


@parts.command("search")
@click.argument("query")
@click.option("--limit", default=10, show_default=True, help="Max results per distributor.")
@click.option("--in-stock", is_flag=True, help="Only parts with stock on hand.")
@click.option("--package", default="", help="Filter by package/case text (e.g. 0603, SOT-23).")
def parts_search(query: str, limit: int, in_stock: bool, package: str) -> None:
    """Search both catalogs for candidates matching QUERY."""
    from circuit_synth.manufacturing.part_search import search

    sys.exit(search(query, limit=limit, in_stock=in_stock, package=package))


@parts.command("detail")
@click.argument("mpn")
def parts_detail(mpn: str) -> None:
    """Full catalog record for one MPN: parameters, offers, stock, pricing."""
    from circuit_synth.manufacturing.part_search import detail

    sys.exit(detail(mpn))


@parts.command("datasheet")
@click.argument("mpn")
@click.option(
    "--out",
    default=".",
    show_default=True,
    type=click.Path(file_okay=False),
    help="Directory to save into (use the part's directory).",
)
@click.option("--filename", default="", help="Override the output filename.")
def parts_datasheet(mpn: str, out: str, filename: str) -> None:
    """Download the datasheet PDF for an MPN (DigiKey first, then Mouser)."""
    from circuit_synth.manufacturing.part_search import fetch_datasheet

    sys.exit(fetch_datasheet(mpn, Path(out), filename))


@parts.command("import")
@click.argument("lcsc_id")
@click.option(
    "--out",
    required=True,
    type=click.Path(exists=True, file_okay=False),
    help="parts/ root of the owning package.",
)
@click.option("--name", default="", help="Part directory name (default: Manufacturer_MPN).")
@click.option("--no-datasheet", is_flag=True, help="Skip the datasheet download.")
@click.option("--overwrite", is_flag=True, help="Replace an existing part directory's files.")
def parts_import(lcsc_id: str, out: str, name: str, no_datasheet: bool, overwrite: bool) -> None:
    """Import symbol, footprint, 3D model, and datasheet for LCSC_ID.

    Fetches the EasyEDA CAD data behind an LCSC part number (find it on
    lcsc.com) and writes a complete part directory. Footprints that exist in
    the bundled standard libraries are referenced instead of copied.
    """
    from circuit_synth.manufacturing.part_import import import_part

    sys.exit(import_part(lcsc_id, Path(out), name=name, datasheet=not no_datasheet, overwrite=overwrite))


@parts.command("model")
@click.argument("part_dir", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--from",
    "source",
    required=True,
    help="STEP file, zip, directory, or URL (manufacturer download).",
)
@click.option(
    "--rotate",
    default="0,0,0",
    show_default=True,
    help="Model rotation in degrees, x,y,z.",
)
@click.option(
    "--offset",
    default="0,0,0",
    show_default=True,
    help="Model offset in mm, x,y,z.",
)
@click.option(
    "--preview",
    default="",
    help="Render the footprint+model from above to this PNG for alignment checks.",
)
def parts_model(part_dir: str, source: str, rotate: str, offset: str, preview: str) -> None:
    """Install a 3D model into PART_DIR and stamp its footprint's model block.

    For parts LCSC doesn't stock (so `cs parts import` can't fetch a model):
    download the STEP from the manufacturer and install it here. Re-running
    replaces the model block, so iterate on --rotate/--offset until the
    --preview render matches the silkscreen.
    """
    from circuit_synth.manufacturing.part_model import install_model

    def triple(value: str) -> tuple[float, float, float]:
        parts_ = [float(v) for v in value.split(",")]
        if len(parts_) != 3:
            raise SystemExit(f"expected x,y,z - got {value!r}")
        return (parts_[0], parts_[1], parts_[2])

    sys.exit(
        install_model(
            Path(part_dir),
            source,
            rotate=triple(rotate),
            offset=triple(offset),
            preview=preview,
        )
    )


@parts.command("min-symbol")
@click.option("--out", required=True, type=click.Path(file_okay=False), help="Part directory to write into.")
@click.option("--name", required=True, help="Symbol name (also the file stem).")
@click.option("--ref", required=True, help="Reference prefix (R, C, U, ...).")
@click.option("--value", required=True, help="Value field.")
@click.option("--footprint", required=True, help="Footprint id LIB:NAME.")
@click.option("--left", "left_pins", multiple=True, help="Left-side pin NUMBER:NAME (top to bottom).")
@click.option("--right", "right_pins", multiple=True, help="Right-side pin NUMBER:NAME (top to bottom).")
def parts_min_symbol(
    out: str,
    name: str,
    ref: str,
    value: str,
    footprint: str,
    left_pins: tuple[str, ...],
    right_pins: tuple[str, ...],
) -> None:
    """Generate a minimal box symbol whose pin numbers match the footprint."""
    from circuit_synth.tools.min_symbol import parse_pin, write_symbol

    if not left_pins and not right_pins:
        raise SystemExit("at least one --left or --right pin is required")
    path = write_symbol(
        Path(out),
        name,
        ref,
        value,
        footprint,
        [parse_pin(p) for p in left_pins],
        [parse_pin(p) for p in right_pins],
    )
    print(f"wrote {path}")


# --------------------------------------------------------------------- docs

@cli.group()
def docs() -> None:
    """Reference document management."""


@docs.command("snapshot")
@click.argument("url")
@click.argument("out", type=click.Path(dir_okay=False))
@click.option("--title", default="", help="Document title (H1).")
@click.option("--note", default="", help="Preamble under the title.")
def docs_snapshot(url: str, out: str, title: str, note: str) -> None:
    """Snapshot URL into a markdown file, only rewriting on real changes."""
    from circuit_synth.tools.html_snapshot import snapshot

    sys.exit(snapshot(url, Path(out), title=title, note=note))


# -------------------------------------------------------------------- setup

@cli.command("setup-kicad")
def setup_kicad() -> None:
    """Register the ${CIRCUIT_SYNTH_LIB} path variable in KiCad's user config.

    The CLI tools set it as an environment variable themselves; this makes
    the KiCad GUI resolve bundled footprints and 3D models too.
    """
    roots = [
        Path.home() / ".config" / "kicad",
        Path.home() / "Library" / "Preferences" / "kicad",
    ]
    config_dirs = sorted(
        (d for root in roots if root.is_dir() for d in root.iterdir() if d.is_dir()),
        key=lambda d: d.name,
    )
    if not config_dirs:
        raise SystemExit("no KiCad user config found; run KiCad once first")

    target = str(library_root())
    for config_dir in config_dirs:
        common = config_dir / "kicad_common.json"
        data = json.loads(common.read_text()) if common.exists() else {}
        env = data.setdefault("environment", {}).setdefault("vars", None)
        if env is None:
            data["environment"]["vars"] = {}
        data["environment"]["vars"][ENV_VAR] = target
        common.write_text(json.dumps(data, indent=2) + "\n")
        print(f"{common}: {ENV_VAR} = {target}")


if __name__ == "__main__":
    cli()
