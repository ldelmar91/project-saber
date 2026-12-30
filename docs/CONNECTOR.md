# Saber in your own Claude app (private trial)

The connector lets a Claude app on this computer use Saber's tools. It uses MCP (Model Context Protocol), a standard way for an AI app to call another program's tools. The app starts `saber mcp` itself and talks to it directly, so nothing is open to the network. Your Claude plan pays for the answers, not Saber's API key.

**What leaves your computer:** the database stays here, but each tool result goes to Anthropic as part of your chat, including Savant rows. Check your Claude account's privacy setting for model training first. This is for private use only: the public version is M13, after the data rights are settled (design doc §12.22).

## Set it up in Claude Desktop
1. Close any Saber dashboard, then install the new package. On Windows a running dashboard locks a file that `uv sync` replaces.
   ```bash
   uv sync
   ```
2. In Claude Desktop, open Settings, then Developer, then Edit Config. It opens the folder with `claude_desktop_config.json`. If you don't see it, the file belongs at `%APPDATA%\Claude\claude_desktop_config.json`.
3. Add this, with your own two paths. `where.exe uv` prints the first. Write each `\` as `\\`, and keep anything already in the file.
   ```json
   {
     "mcpServers": {
       "saber": {
         "command": "C:\\path\\to\\uv.exe",
         "args": [
           "run", "--no-sync", "--directory", "C:\\path\\to\\project-saber",
           "python", "-m", "saber.cli", "mcp"
         ]
       }
     }
   }
   ```
4. Quit Claude Desktop fully (from the system tray too) and open it again. Saber should be listed with the chat's connectors.

The command runs Python rather than `saber` so that an open Claude app doesn't lock `saber.exe` and stop `uv sync`. `--no-sync` stops `uv` from changing the installation each time the app starts.

To remove it, delete the `saber` entry and restart the app.

## What Claude gets
- **Instructions:** `context/connector.md`, a short set of rules. Claude Code passes them to the model. Whether Claude Desktop does isn't documented, so the trial checks.
- **`guide`:** the rest of `context/`, one topic at a time (`rules`, `glossary`, `metrics`, `schema`, `examples`), because it is too long for the instructions.
- **The agent's eight tools,** unchanged, including read-only `run_sql`.

## If it doesn't work
- The log is `mcp-server-saber.log` in `%LOCALAPPDATA%\Claude\logs`.
- "does not exist. Run `saber load` first" means the database isn't where Saber looks: `data/saber.duckdb` in the folder after `--directory`.
- `saber load` and `saber transform` need the database to themselves. If one says it can't open the database, wait for Claude's answer to finish and run it again.
