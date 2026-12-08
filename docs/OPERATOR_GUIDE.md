# SES 4.1 MCP Operator Guide

## Authorized source configuration

Copy `config.example.json` to the untracked `local-config.json`. Set
`fortran_source_roots` only to authorized, read-only source directories and
`ses_documentation_roots` only to authorized `.txt`, `.md`, or `.rst` material.
Set `source_index_root` to a managed writable directory, normally
`runs/source-index`. Limits bound file count, individual bytes, and returned results.

The scanner accepts FORTRAN extensions `.f`, `.for`, `.ftn`, `.f77`, `.f90`, `.f95`,
`.f03`, and `.f08`; ignores VCS/generated directories; does not follow symlinks; and
validates resolved containment. It never compiles, executes, imports, or edits source.
Index replacement is atomic. Rebuild after status reports `stale`.

Mapping records are JSON and must use `kind` `input` or `output` and status
`verified`, `inferred`, `proposed`, or `unknown`. Invalid records are rejected. The
shipped file is schema guidance only and contains no asserted SES mapping. Treat the
generated index as sensitive because it contains extracted source structure even
though MCP responses are bounded.

Known limits: this is not a compiler front end. Preprocessor conditionals, complex
fixed-form dialect extensions, `ENTRY`, aliases/equivalences, indirect calls, and
general function-reference resolution are not complete. Check `parser_coverage`,
warnings, ambiguity, and hashes before citing a result.

## Purpose

This guide covers local installation, Codex registration, verification, upgrades, and
troubleshooting for the SES 4.1 MCP on Windows. See `USER_GUIDE.md` for engineering
workflows and tool behaviour.

## Prerequisites

- Windows with Python 3.11 or newer
- Internet access or a local package cache for the first dependency/build-backend install
- A locally supplied SES 4.1 installation containing `SES41.exe` and `Printer.ctl`
- The SES MCP project in a writable directory
- Codex CLI or Codex desktop when Codex will be the MCP client

Do not place proprietary SES executables, manuals, models, or generated run artifacts
under source control.

An already populated virtual environment can run and test the MCP offline. Building a
fresh wheel or environment still requires the declared packages to be available from a
package index or local cache.

## Initial installation

Open PowerShell in the project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
Copy-Item .\config.example.json .\local-config.json
```

Edit `local-config.json`. Relative paths are resolved from the configuration file's
directory. A typical local configuration is:

```json
{
  "installation_dir": "SES Version 4.1",
  "run_root": "runs",
  "model_roots": ["SES Version 4.1/Samples"],
  "third_party_dir": "SES Version 4.1/in and output",
  "timeout_seconds": 300
}
```

Only models beneath `model_roots` or the managed scenario directory can be executed.
Add other trusted model directories explicitly rather than broadening access to an
entire drive or user profile.

## Register with Codex

Use absolute paths for both Python and the configuration. For this installation:

```powershell
codex mcp add ses41 `
  --env 'SES_MCP_CONFIG=C:\path\to\ses-mcp\local-config.json' `
  -- 'C:\path\to\ses-mcp\.venv\Scripts\python.exe' `
  -m ses_mcp.server stdio
```

The `--` separates Codex options from the local stdio server command. The same MCP
configuration is shared by Codex CLI and the Codex IDE/desktop environment.

Verify the stored registration:

```powershell
codex mcp get ses41
codex mcp list
```

The expected registration has:

- Status `enabled`
- Transport `stdio`
- The absolute `.venv\Scripts\python.exe` command
- Arguments `-m ses_mcp.server stdio`
- Environment variable `SES_MCP_CONFIG` present

Codex masks the environment-variable value in listing output.

## Verify the server

Run the unit and integration suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run the real stdio discovery smoke test from a normal local PowerShell process:

```powershell
.\.venv\Scripts\python.exe .\scripts\smoke_mcp_stdio.py
```

The smoke test initializes MCP, verifies the expected tool names, and calls
`get_installation_info`. Some restricted application sandboxes cannot initialize the
Windows async pipe loop correctly; in that case, run this command directly in a normal
PowerShell terminal.

From Codex, ask to show live SES tool discovery and call `get_installation_info`. A
healthy installation reports `ready: true`. Tool discovery proves which version is
actually loaded; source files alone do not prove that a running MCP process reloaded.

## Apply an update

After pulling or editing the project:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
```

The editable installation points at the working source tree, but an already running
MCP process retains its old imports. Restart or reload the Codex MCP connection after
code changes. If the client still shows the old tool list, restart Codex and perform
live discovery again.

If the executable or configuration path changed, replace the registration:

```powershell
codex mcp remove ses41
codex mcp add ses41 `
  --env 'SES_MCP_CONFIG=C:\absolute\path\to\local-config.json' `
  -- 'C:\absolute\path\to\.venv\Scripts\python.exe' `
  -m ses_mcp.server stdio
```

## Operational directories

- `runs/<run-id>`: isolated SES executions and manifests
- `runs/scenarios/<scenario-id>`: generated immutable scenario models
- `runs/studies/<study-id>`: parameter-study manifests
- `runs/reports/<report-id>`: JSON and CSV screening reports

These directories are intentionally ignored by Git. Back them up separately when run
evidence must be retained.

## Troubleshooting

### The MCP is missing from Codex

Run `codex mcp get ses41`. If it is absent, register it again with absolute paths. If it
is disabled, enable or recreate the registration in the Codex MCP settings.

### New tools do not appear

The client is connected to an older server process. Restart or reload the connection,
then perform live tool discovery. Confirm that `codex mcp get ses41` points to this
project's virtual environment.

### `get_installation_info` reports `ready: false`

Check the configured installation path, `SES41.exe`, `Printer.ctl`, and write access to
`run_root`. `DFORMSG.DLL` appearing in executable import strings is diagnostic evidence,
not by itself a readiness failure; the verified direct SES run is authoritative.

### A model path is rejected

Resolve the model's absolute path and add its containing trusted directory to
`model_roots`. Generated scenarios are permitted automatically. Do not use path
traversal, links, or junctions to bypass configured roots.

### SES launches incorrectly or shows a relocation error

Do not launch this legacy QuickWin executable using hidden-window or
`CREATE_NO_WINDOW` modes. The MCP runner uses the verified normal launch mode.

### Static validation passes but SES fails

Static validation checks supported records and references; it does not reproduce the
solver's dynamic checks. Review `get_run_status`, the run manifest, log tails, and raw
`.PRN` output. Keep failed artifacts with the run ID.

### The stdio smoke test times out in a restricted sandbox

Run it from a normal local PowerShell process. Unit tests can still validate the code,
but only a real client handshake establishes live MCP connectivity.

## Handover checklist

- `local-config.json` contains correct, appropriately narrow paths.
- `get_installation_info` reports `ready: true`.
- The full test suite passes.
- The stdio smoke test succeeds outside restricted sandboxes.
- `codex mcp get ses41` shows the expected executable, arguments, and environment.
- Live discovery shows the current tool list.
- A known SES sample completes and its result can be read through MCP.
- Operators understand that SES/MCP success is not an engineering-validity or
  standards-compliance determination.

